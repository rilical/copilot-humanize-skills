"""Read-only evidence collectors. Nothing here interprets or classifies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import time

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
    """Parse `git diff --numstat -z` records, including rename pairs."""
    fields = [field for field in text.split("\x00") if field != ""]
    records = []
    index = 0
    while index < len(fields):
        parts = fields[index].split("\t")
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
    `(records, exceeded)`: `exceeded` is True exactly when the deadline cut the walk
    short, so the caller can attach one `acquisition_deadline_exceeded` limitation to
    the overall result instead of silently returning an incomplete list that looks
    complete.
    """
    if not commits:
        return (), False
    last_status = {}
    exceeded = False
    # `commits` is newest-first (matching `git log`'s default order); walk it in
    # chronological order so "last event" means the most recent commit, not the first.
    for commit in reversed(commits):
        if time.monotonic() - start >= budget:
            exceeded = True
            break
        sha = commit["sha"]
        per_commit = run_command(
            git_argv("diff", "--name-status", "-z", "-M", "{0}^".format(sha), sha), cwd=cwd
        )
        if per_commit.exit_code != 0:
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
    return tuple(transient), exceeded


@dataclass(frozen=True)
class GitEvidence:
    repo_root: str
    head_sha: str
    branch: str
    base_ref: str
    merge_base: str
    commits: tuple
    files: tuple
    diff_text: str
    diff_truncated: bool
    # `None` means "never checked" (skipped by the deadline, or no repository to
    # check at all) — distinct from `False`, which means git status was actually
    # run and reported clean. Conflating the two would report a genuinely dirty
    # worktree as confidently clean whenever the check was merely skipped.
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
    """
    limitations = list(capabilities.notes)
    if not capabilities.in_git_repo:
        # No git status check ever ran here, so `worktree_dirty` is unknown (`None`),
        # not a guessed-clean `False`.
        return GitEvidence(
            None, None, None, None, None, (), (), "", False, None, tuple(limitations), ()
        )

    start = time.monotonic()
    budget = MAX_TOTAL_ACQUISITION_SECONDS

    def time_remains() -> bool:
        return time.monotonic() - start < budget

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
            log = run_command(
                git_argv("log", "--format=%H%x1f%s", "--max-count={0}".format(MAX_COMMITS), span),
                cwd=cwd,
            )
            if log.exit_code == 0:
                parsed = []
                # A commit subject is free text an author wrote, so it gets the same
                # scan-before-storage guarantee as diff text: without this, a
                # credential or a prompt-injection line committed to history would
                # survive into the returned `commits` tuple even though the separate
                # `Source` built below from the same raw `log.stdout` is already
                # scanned clean.
                for line in log.stdout.splitlines():
                    if "\x1f" in line:
                        sha, subject = line.split("\x1f", 1)
                        subject, subject_codes = scan_and_redact(subject)
                        for code in subject_codes:
                            if code not in limitations:
                                limitations.append(code)
                        parsed.append({"sha": sha, "subject": subject})
                commits = tuple(parsed)
                sources.append(
                    make_source(
                        ids,
                        source_type="commit",
                        locator="git log {0}".format(span),
                        content=log.stdout,
                        observed_sha=head,
                    )
                )
        else:
            deadline_exceeded = True

        counts = ()
        if time_remains():
            numstat = run_command(
                git_argv("diff", "--numstat", "-z", "-M", capabilities.merge_base, "HEAD"), cwd=cwd
            )
            counts = parse_numstat_z(numstat.stdout) if numstat.exit_code == 0 else ()
        else:
            deadline_exceeded = True

        statuses = ()
        if time_remains():
            name_status = run_command(
                git_argv("diff", "--name-status", "-z", "-M", capabilities.merge_base, "HEAD"),
                cwd=cwd,
            )
            if name_status.exit_code == 0:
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
                # between it and the numstat call above) or it ran and simply did
                # not report this path. Defaulting to `"M"` here previously turned a
                # real rename or deletion into a confidently wrong "modified" record
                # whenever that race happened; numstat and name-status must now be
                # atomic from this result's perspective, so the file is omitted
                # rather than guessed. `deadline_exceeded` (set above whenever the
                # name-status check was skipped) documents that this list is partial.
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
            limitations.append("diff_truncated")
        remaining_capacity = MAX_CHANGED_PATHS - len(merged)
        if remaining_capacity > 0:
            if time_remains():
                known_paths = {item["path"] for item in merged}
                transient, transient_exceeded = _transient_deletions(
                    cwd, commits, known_paths, start, budget
                )
                merged.extend(transient[:remaining_capacity])
                if transient_exceeded:
                    deadline_exceeded = True
            else:
                deadline_exceeded = True
        files = tuple(merged)
        if files and all(item["binary"] for item in files):
            limitations.append("binary_only_diff")

        if time_remains():
            diff = run_command(
                git_argv("diff", "--unified=3", "-M", capabilities.merge_base, "HEAD"),
                cwd=cwd,
                max_bytes=max_diff_bytes,
            )
            if diff.exit_code == 0:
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
                diff_truncated = diff.truncated or diff_source.status == "truncated"
                if diff_truncated and "diff_truncated" not in limitations:
                    limitations.append("diff_truncated")
                sources.append(diff_source)
        else:
            deadline_exceeded = True
            # `diff_text` stays `""` here; without this, `diff_truncated` would also
            # stay `False`, and that combination is indistinguishable from a
            # genuinely empty, fully-acquired diff. Marking it truncated is a
            # deliberately incomplete-shaped signal instead of a success-shaped one,
            # and `acquisition_deadline_exceeded` (appended below) says why.
            diff_truncated = True
            if "diff_truncated" not in limitations:
                limitations.append("diff_truncated")

    worktree_dirty = None
    if time_remains():
        status = run_command(git_argv("status", "--porcelain=v1", "-z"), cwd=cwd)
        # `exit_code != 0` (the status check itself failed) also leaves this
        # unknown rather than reporting a guessed-clean `False`.
        if status.exit_code == 0:
            worktree_dirty = status.stdout.strip("\x00").strip() != ""
    else:
        deadline_exceeded = True

    # Pre-storage scanning happens inside make_source. Its verdicts are facts about
    # this acquisition, so they are merged into the evidence limitations rather than
    # left buried on individual source records.
    for source in sources:
        for code in source.limitations:
            if code not in limitations:
                limitations.append(code)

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
