"""Read-only evidence collectors. Nothing here interprets or classifies."""

from __future__ import annotations

from dataclasses import dataclass
from time import monotonic
from typing import Optional

from humanize_common.humanize_runtime import (
    MAX_CHANGED_PATHS,
    MAX_COMMITS,
    MAX_DIFF_BYTES,
    MAX_TOTAL_ACQUISITION_SECONDS,
    Capabilities,
    SourceIds,
    make_source,
    run_command,
    scan_and_redact,
)

GIT_PREFIX = ("git", "--no-pager", "-c", "color.ui=false")


def git_argv(*args: str) -> tuple:
    """Build a git argv array. Values are always separate elements."""
    return GIT_PREFIX + tuple(args)


def parse_numstat_z(text: str) -> tuple:
    """Parse `git diff --numstat -z` records, including rename pairs.

    Only the first two tabs in a record are structural: `--numstat` writes
    `additions<TAB>deletions<TAB>path`, and with `-z` the path is *not* quoted or
    escaped, so everything after that second tab is the path verbatim — a tab
    inside a filename included (a path may hold any byte except NUL and `/`).
    Splitting on every tab therefore cut such a path at its first embedded tab, and
    because the shortened name then matched nothing in the name-status stream, the
    file was dropped from the evidence altogether rather than merely misnamed.
    `maxsplit=2` keeps the path byte-exact.
    """
    fields = [field for field in text.split("\x00") if field != ""]
    records = []
    index = 0
    while index < len(fields):
        parts = fields[index].split("\t", 2)
        if len(parts) < 3:
            index += 1
            continue
        additions, deletions, inline_path = parts[0], parts[1], parts[2]
        if inline_path == "":
            old_path = fields[index + 1] if index + 1 < len(fields) else ""
            new_path = fields[index + 2] if index + 2 < len(fields) else ""
            path = new_path or old_path
            index += 3
        else:
            path = inline_path
            index += 1
        binary = additions == "-" or deletions == "-"
        records.append(
            {
                "path": path,
                "additions": 0 if binary else int(additions),
                "deletions": 0 if binary else int(deletions),
                "binary": binary,
            }
        )
    return tuple(records)


def parse_name_status_z(text: str) -> tuple:
    """Parse `git diff --name-status -z` records, including rename pairs."""
    fields = [field for field in text.split("\x00") if field != ""]
    records = []
    index = 0
    while index < len(fields):
        status = fields[index]
        if status[:1] in ("R", "C"):
            old_path = fields[index + 1] if index + 1 < len(fields) else ""
            new_path = fields[index + 2] if index + 2 < len(fields) else ""
            records.append({"path": new_path, "status": status, "old_path": old_path})
            index += 3
        else:
            path = fields[index + 1] if index + 1 < len(fields) else ""
            records.append({"path": path, "status": status, "old_path": None})
            index += 2
    return tuple(records)


def _failure_code(result) -> Optional[str]:
    """Name the typed limitation for one failed command, or `None` if it succeeded.

    A nonzero exit is not a nuance to be swallowed: it means this collector does not
    know what the repository contains, which is a different statement from "the
    repository contains nothing". The two failure codes stay separate because a
    timeout (the command was still running when the per-call budget ran out) and a
    hard failure (git refused: unknown revision, corrupt object, held lock) call for
    different reader judgements. Only `result.stderr_category`, a fixed vocabulary
    value, is ever consulted; raw stderr is never stored anywhere by design and is
    not even a field on `CommandResult`.
    """
    if result.exit_code == 0:
        return None
    if result.stderr_category == "timeout":
        return "command_timed_out"
    return "git_command_failed"


def _note(limitations: list, code: str) -> None:
    """Append one typed limitation code, keeping the list duplicate-free."""
    if code and code not in limitations:
        limitations.append(code)


def _transient_deletions(
    cwd: str, commits: tuple, known_paths: set, start: float, budget: float
) -> tuple:
    """Find paths deleted somewhere inside the commit range but absent from `known_paths`.

    A direct two-point diff nets a path that was added and later removed within the
    same range to *nothing*: the path exists at neither endpoint, so it never appears
    in `git diff merge_base..HEAD`. `test_delete_only_branch_lists_every_deleted_path`'s
    docstring states the underlying rule this collector must not violate: a file that
    was part of history inside the reviewed range must not vanish from the evidence.
    This walks each commit in the range oldest-first and keeps the last status seen per
    path, so a path whose last event was a delete is reported even when the net diff is
    silent about it.

    An add-then-rename-then-delete chain (add A, rename A -> B, delete B) is the same
    problem one hop removed: neither A nor B exists at either endpoint, so a naive walk
    that only tracks the *current* status per path reports bare "B deleted" with no
    trace that B was ever A. `last_status` therefore keeps a small record per path
    (`status`, `old_path`) instead of a bare status string: a rename transfers the
    *origin* path forward — the first name ever seen in the chain, not just the
    immediate predecessor — so a multi-hop rename still resolves back to where the
    file entered the range, and a delete that follows a rename keeps that origin
    rather than reporting a bare "D" with no lineage.

    This loop can issue up to `MAX_COMMITS` extra `git diff --name-status` calls, one
    per commit in range, and none of them individually is expensive — but with no
    aggregate cap of its own, a long-lived branch with many commits could still blow
    through the acquisition's overall time budget. `start`/`budget` are the same
    monotonic reference and `MAX_TOTAL_ACQUISITION_SECONDS` window `collect_git` uses
    for its own checks, so this loop shares one deadline with the rest of collection
    instead of enforcing its own separate, uncoordinated limit. Returns
    `(records, exceeded, codes)`: `exceeded` is True exactly when the deadline cut the
    walk short, and `codes` carries typed limitations for any commit whose diff failed
    or came back clipped, so the caller can attach them to the overall result instead
    of silently returning an incomplete list that looks complete.

    `<sha>^ <sha>` has no meaning for a commit with no parent, so a root commit in
    range (a shallow clone's boundary, or an orphan branch) makes that one call fail.
    Continuing past it used to leave no trace at all; the failure is now reported as
    `git_command_failed` like any other, because a lineage walk with a hole in it must
    not be presented as a complete one.
    """
    if not commits:
        return (), False, ()
    last_status = {}
    exceeded = False
    codes = []
    # `commits` is newest-first (matching `git log`'s default order); walk it in
    # chronological order so "last event" means the most recent commit, not the first.
    for commit in reversed(commits):
        if monotonic() - start >= budget:
            exceeded = True
            break
        sha = commit["sha"]
        per_commit = run_command(
            git_argv("diff", "--name-status", "-z", "-M", "{0}^".format(sha), sha), cwd=cwd
        )
        failure = _failure_code(per_commit)
        if failure:
            _note(codes, failure)
            continue
        if per_commit.truncated:
            # A `-z` record stream cut mid-record cannot be parsed as complete: the
            # tail record would be half a path or a status with no path at all.
            _note(codes, "diff_truncated")
            continue
        for record in parse_name_status_z(per_commit.stdout):
            status = record["status"]
            path = record["path"]
            if status[:1] in ("R", "C") and record["old_path"]:
                old_path = record["old_path"]
                # Carry the chain's original origin forward: if `old_path` was itself
                # already a rename target earlier in the walk, reuse the origin it
                # already carried instead of resetting it to this immediate hop.
                previous = last_status.pop(old_path, None)
                origin = previous["old_path"] if previous and previous["old_path"] else old_path
                last_status[path] = {"status": status, "old_path": origin}
            else:
                # A plain add/modify/delete: if `path` already carries lineage from
                # being a rename target earlier in the walk (for example it is now
                # being deleted), preserve that lineage instead of discarding it.
                origin = last_status.get(path, {}).get("old_path")
                last_status[path] = {"status": status, "old_path": origin}
    transient = []
    for path, info in last_status.items():
        if path not in known_paths and info["status"][:1] == "D":
            record = {
                "path": path,
                "status": info["status"],
                "additions": 0,
                "deletions": 0,
                "binary": False,
            }
            if info["old_path"]:
                record["old_path"] = info["old_path"]
            transient.append(record)
    return tuple(transient), exceeded, tuple(codes)


@dataclass(frozen=True)
class GitEvidence:
    """Literal, read-only facts about one local repository state.

    Every string field here — `repo_root`, each `path`/`old_path` inside `files`,
    `branch`, `base_ref`, `merge_base`, the commit subjects — is a *structural
    identifier taken verbatim from the repository*, and it is deliberately not
    redacted, normalised, escaped or shortened: fidelity is the whole point of this
    collector, and a path a reviewer cannot copy back to git is worse than no path.
    Byte-exactness is not trust. These values are attacker-influenceable — anyone
    who can push a branch chooses its name, and anyone who can commit chooses a
    filename — so they remain untrusted data for every downstream phase. (Free text
    that carries no structural meaning, namely commit subjects and stored `Source`
    content, is scanned and redacted before it lands here; the identifiers are not,
    because altering them would break the thing they exist to provide.)

    Downstream consumers must therefore treat all of it as inert data: never execute
    it, never interpolate it into a shell (`git_argv` keeps every value a separate
    argv element for the same reason), and never render it into a prompt or a
    document in a position where it could read as an instruction. `sources` carry
    `trust="untrusted"` to say the same thing about stored content; these fields
    carry no such marker of their own, so this docstring is where that contract
    lives.
    """

    # Every field below that a real result can leave unset is annotated `Optional`
    # rather than `str`/`bool`: the non-repository return path supplies `None` for
    # all five string fields, a detached HEAD has no `branch`, and unrelated
    # histories have no `merge_base`. Declaring them plain `str` told a reader (and
    # any type checker) that they are always present, which is the same
    # confidently-wrong shape this collector exists to avoid.
    repo_root: Optional[str]
    head_sha: Optional[str]
    branch: Optional[str]
    base_ref: Optional[str]
    merge_base: Optional[str]
    commits: tuple
    files: tuple
    diff_text: str
    # True whenever the file/diff evidence is *known incomplete* for any reason: the
    # unified diff was clipped by the byte cap, the changed-path list hit
    # `MAX_CHANGED_PATHS`, a `-z` record stream came back clipped, or the diff was
    # never acquired at all (failed, timed out, or skipped by the deadline). It never
    # means "some diff text was collected and the rest is fine".
    diff_truncated: bool
    # `None` means "never checked" (skipped by the deadline, the command failed, or
    # there is no repository to check at all) — distinct from `False`, which means
    # git status was actually run and reported clean. Conflating the two would report
    # a genuinely dirty worktree as confidently clean whenever the check was merely
    # skipped or failed.
    worktree_dirty: Optional[bool]
    limitations: tuple
    sources: tuple


def collect_git(
    capabilities: Capabilities,
    *,
    cwd: str,
    ids: SourceIds,
    max_diff_bytes: int = MAX_DIFF_BYTES,
) -> GitEvidence:
    """Collect literal local Git facts. No claim, cause or risk is produced.

    `collect_git` can issue several git subprocesses — a commit log, a numstat diff,
    a name-status diff, up to `MAX_COMMITS` extra lineage diffs inside
    `_transient_deletions`, a unified diff and a status check — and each has its own
    per-call timeout, but nothing previously capped their *sum*. A long-lived branch
    with many commits could keep this function running well past what a caller
    waiting on it would consider reasonable. `start`/`budget` below are a single
    monotonic deadline shared by every checkpoint in this function, including the
    lineage loop: once the budget is spent, no further command is issued, and the
    result is returned with whatever was already collected plus a typed
    `acquisition_deadline_exceeded` limitation — a typed partial result, never a hang.

    The deadline is checked *before* each command is launched, never during one, so
    it bounds when work stops being started rather than interrupting work already
    running. The worst-case wall time is therefore the aggregate budget plus at most
    one per-command timeout (`MAX_COMMAND_SECONDS`): a command started with a
    sliver of budget left still gets its full per-call allowance, and after it
    returns the next checkpoint declines to start anything more. That bound is
    deliberate — killing a call mid-flight would buy a tighter limit in exchange for
    output that cannot be parsed as complete.

    Every command is also checked for failure and for truncation, and neither is ever
    absorbed into a success-shaped default. A phase that failed contributes a typed
    `command_timed_out`/`git_command_failed` limitation and *no* data; a phase whose
    output was clipped contributes a typed `log_truncated`/`diff_truncated` limitation
    and only the records that are provably whole. "Nothing was collected" and
    "collection failed" are never allowed to look the same from the outside.
    """
    limitations = list(capabilities.notes)
    if not capabilities.in_git_repo:
        # No git status check ever ran here, so `worktree_dirty` is unknown (`None`),
        # not a guessed-clean `False`.
        return GitEvidence(
            None, None, None, None, None, (), (), "", False, None, tuple(limitations), ()
        )

    start = monotonic()
    budget = MAX_TOTAL_ACQUISITION_SECONDS

    def time_remains() -> bool:
        return monotonic() - start < budget

    head = capabilities.head_sha
    sources = []
    commits = ()
    files = ()
    diff_text = ""
    diff_truncated = False
    deadline_exceeded = False

    if capabilities.merge_base:
        span = "{0}..HEAD".format(capabilities.merge_base)

        if time_remains():
            # Ask for one commit *more* than the cap. `--max-count=MAX_COMMITS`
            # returns exactly `MAX_COMMITS` records whether the range holds that many
            # or ten thousand, so a capped history is indistinguishable from an
            # exactly-full one; the extra record makes "there are more" a fact we
            # observed rather than a guess, and it is trimmed off before anything is
            # stored so the cap itself still holds.
            log = run_command(
                git_argv(
                    "log",
                    "--format=%H%x1f%s",
                    "--max-count={0}".format(MAX_COMMITS + 1),
                    span,
                ),
                cwd=cwd,
            )
            failure = _failure_code(log)
            if failure:
                # No commits, no commit `Source`: a failed log is not an empty range,
                # and `commits` stays `()` with the failure named rather than a
                # silent, success-shaped empty tuple.
                _note(limitations, failure)
            else:
                lines = log.stdout.splitlines()
                if log.truncated:
                    # The byte cap cut the stream mid-line, so the final line may be
                    # half a subject (or half a sha). Drop it rather than store a
                    # fabricated commit record.
                    lines = lines[:-1]
                    _note(limitations, "log_truncated")
                if len(lines) > MAX_COMMITS:
                    lines = lines[:MAX_COMMITS]
                    _note(limitations, "log_truncated")
                parsed = []
                # A commit subject is free text an author wrote, so it gets the same
                # scan-before-storage guarantee as diff text: without this, a
                # credential or a prompt-injection line committed to history would
                # survive into the returned `commits` tuple even though the separate
                # `Source` built below from the same log text is already scanned
                # clean.
                for line in lines:
                    if "\x1f" in line:
                        sha, subject = line.split("\x1f", 1)
                        subject, subject_codes = scan_and_redact(subject)
                        for code in subject_codes:
                            _note(limitations, code)
                        parsed.append({"sha": sha, "subject": subject})
                commits = tuple(parsed)
                # The stored `Source` carries exactly the lines the `commits` tuple
                # was built from — not `log.stdout`, which may hold the extra
                # cap-probe commit or a clipped trailing line that was deliberately
                # discarded above. Storing the raw text instead would put records in
                # the bundle that this evidence explicitly refuses to claim.
                commit_source = make_source(
                    ids,
                    source_type="commit",
                    locator="git log {0}".format(span),
                    content="\n".join(lines),
                    observed_sha=head,
                    status="truncated" if log.truncated else "available",
                )
                if commit_source.status == "truncated":
                    # `make_source` applies its own `MAX_SOURCE_CONTENT_BYTES` cap, so
                    # the stored history can be short even when the command returned
                    # everything. Either way the reader must not treat it as whole.
                    _note(limitations, "log_truncated")
                sources.append(commit_source)
        else:
            deadline_exceeded = True

        counts = ()
        file_streams_incomplete = False
        if time_remains():
            numstat = run_command(
                git_argv("diff", "--numstat", "-z", "-M", capabilities.merge_base, "HEAD"), cwd=cwd
            )
            failure = _failure_code(numstat)
            if failure:
                _note(limitations, failure)
                file_streams_incomplete = True
            elif numstat.truncated:
                # A `-z` stream cut by the byte cap ends in a partial record: half a
                # path, or a count with no path at all. Parsing it as complete would
                # invent a changed file, so the whole stream is refused and the
                # result is marked explicitly incomplete instead.
                _note(limitations, "diff_truncated")
                diff_truncated = True
                file_streams_incomplete = True
            else:
                counts = parse_numstat_z(numstat.stdout)
        else:
            deadline_exceeded = True

        statuses = ()
        if time_remains():
            name_status = run_command(
                git_argv("diff", "--name-status", "-z", "-M", capabilities.merge_base, "HEAD"),
                cwd=cwd,
            )
            failure = _failure_code(name_status)
            if failure:
                _note(limitations, failure)
                file_streams_incomplete = True
            elif name_status.truncated:
                _note(limitations, "diff_truncated")
                diff_truncated = True
                file_streams_incomplete = True
            else:
                statuses = parse_name_status_z(name_status.stdout)
        else:
            deadline_exceeded = True

        status_by_path = {item["path"]: item for item in statuses}
        merged = []
        for item in counts[:MAX_CHANGED_PATHS]:
            status_record = status_by_path.get(item["path"])
            if status_record is None:
                # Status was never independently acquired for this path — either the
                # name-status call never ran (the acquisition deadline expired
                # between it and the numstat call above, or the call failed), or it
                # ran and simply did not report this path. Defaulting to `"M"` here
                # previously turned a real rename or deletion into a confidently
                # wrong "modified" record whenever that happened; numstat and
                # name-status must now be atomic from this result's perspective, so
                # the file is omitted rather than guessed. `deadline_exceeded` or the
                # phase's own typed failure limitation documents that this list is
                # partial.
                continue
            record = {
                "path": item["path"],
                "status": status_record["status"],
                "additions": item["additions"],
                "deletions": item["deletions"],
                "binary": item["binary"],
            }
            # An ordinary two-point rename/copy carries the same `old_path` lineage
            # the transient-deletion records already attach, so both rename shapes
            # are consistent rather than only one of them keeping the origin path.
            if status_record.get("old_path"):
                record["old_path"] = status_record["old_path"]
            merged.append(record)
        if len(counts) > MAX_CHANGED_PATHS:
            _note(limitations, "diff_truncated")
            # The limitation alone left `diff_truncated=False` on the record itself,
            # so a consumer reading the field rather than the code saw a complete
            # file list. The cap is a truncation of this evidence, so it is stated in
            # both places.
            diff_truncated = True
        remaining_capacity = MAX_CHANGED_PATHS - len(merged)
        if file_streams_incomplete:
            # Neither `known_paths` nor the two-point file list can be trusted when a
            # file stream failed or was clipped, so the lineage walk is skipped
            # entirely rather than emitting deletion records against an unknown
            # baseline. `merged` is already empty in that case; nothing is guessed.
            merged = []
        elif time_remains():
            known_paths = {item["path"] for item in merged}
            transient, transient_exceeded, transient_codes = _transient_deletions(
                cwd, commits, known_paths, start, budget
            )
            # The walk runs even when `remaining_capacity` is 0. Skipping it there
            # was cheaper, but it made "the cap left no room for the lineage top-up"
            # indistinguishable from "there was nothing to top up": the two-point
            # cap check above only fires when `len(counts)` *exceeds*
            # `MAX_CHANGED_PATHS`, so a two-point list that fills the cap exactly
            # left the evidence looking complete while a real deleted path was
            # missing from it. The walk is bounded by the same shared deadline as
            # every other phase, so learning the truth here cannot run unbounded.
            accepted = transient[: max(remaining_capacity, 0)]
            merged.extend(accepted)
            if len(accepted) < len(transient):
                # Dropping a transient record because the cap is full is a
                # truncation of this evidence exactly like the two-point cap is,
                # stated in both the field and the limitation so a consumer reading
                # either one sees an incomplete file list rather than a complete-
                # looking one.
                _note(limitations, "diff_truncated")
                diff_truncated = True
            if transient_exceeded:
                deadline_exceeded = True
            for code in transient_codes:
                _note(limitations, code)
                if code == "diff_truncated":
                    diff_truncated = True
        else:
            deadline_exceeded = True
        files = tuple(merged)
        if files and all(item["binary"] for item in files):
            _note(limitations, "binary_only_diff")

        if time_remains():
            diff = run_command(
                git_argv("diff", "--unified=3", "-M", capabilities.merge_base, "HEAD"),
                cwd=cwd,
                max_bytes=max_diff_bytes,
            )
            failure = _failure_code(diff)
            if failure:
                # A failed diff leaves `diff_text` empty, which on its own is
                # indistinguishable from a genuinely empty, fully-acquired diff. The
                # result is marked explicitly incomplete and the failure named, so
                # the absence is never read as "there was nothing to show".
                _note(limitations, failure)
                diff_truncated = True
                _note(limitations, "diff_truncated")
            else:
                diff_source = make_source(
                    ids,
                    source_type="diff",
                    locator="git diff {0}".format(span),
                    content=diff.stdout,
                    observed_sha=head,
                    max_bytes=max_diff_bytes,
                    status="truncated" if diff.truncated else "available",
                )
                # `diff_source.content` is the scanned-and-truncated text; using
                # anything else here would let a redacted secret survive in
                # `evidence.diff_text` even though it was removed from the stored
                # `Source`.
                diff_text = diff_source.content
                if diff.truncated or diff_source.status == "truncated":
                    diff_truncated = True
                if diff_truncated:
                    _note(limitations, "diff_truncated")
                sources.append(diff_source)
        else:
            deadline_exceeded = True
            # `diff_text` stays `""` here; without this, `diff_truncated` would also
            # stay `False`, and that combination is indistinguishable from a
            # genuinely empty, fully-acquired diff. Marking it truncated is a
            # deliberately incomplete-shaped signal instead of a success-shaped one,
            # and `acquisition_deadline_exceeded` (appended below) says why.
            diff_truncated = True
            _note(limitations, "diff_truncated")

    worktree_dirty = None
    if time_remains():
        status = run_command(git_argv("status", "--porcelain=v1", "-z"), cwd=cwd)
        failure = _failure_code(status)
        if failure:
            # The check itself failed, so dirtiness stays unknown (`None`) rather
            # than a guessed-clean `False`, and the failure is named so the unknown
            # is not mistaken for "not applicable".
            _note(limitations, failure)
        else:
            # Truncation needs no separate handling here, unlike every other phase.
            # `--porcelain=v1 -z` emits at least one record per dirty entry, so a
            # clipped stream is still a nonempty stream and "nonempty means dirty"
            # stays true wherever the byte cap fell; and `run_command` only reports
            # `truncated=True` when the raw output was longer than the cap, so a
            # clipped result can never arrive empty and read as clean. The answer is
            # a single bit that clipping cannot flip, so no limitation is warranted
            # — `test_clipped_worktree_status_still_reports_a_dirty_worktree` pins
            # that. (A clipped stream does mean the individual entries are not all
            # present, but this collector never stores them; only the bit.)
            worktree_dirty = status.stdout.strip("\x00").strip() != ""
    else:
        deadline_exceeded = True

    # Pre-storage scanning happens inside make_source. Its verdicts are facts about
    # this acquisition, so they are merged into the evidence limitations rather than
    # left buried on individual source records.
    for source in sources:
        for code in source.limitations:
            _note(limitations, code)

    if deadline_exceeded and "acquisition_deadline_exceeded" not in limitations:
        limitations.append("acquisition_deadline_exceeded")

    return GitEvidence(
        capabilities.repo_root,
        head,
        capabilities.branch,
        capabilities.base_ref,
        capabilities.merge_base,
        commits,
        files,
        diff_text,
        diff_truncated,
        worktree_dirty,
        tuple(limitations),
        tuple(sources),
    )
