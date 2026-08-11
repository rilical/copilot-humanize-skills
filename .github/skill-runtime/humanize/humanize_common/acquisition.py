"""Read-only evidence collectors. Nothing here interprets or classifies."""

from __future__ import annotations

from dataclasses import dataclass

from humanize_common.humanize_runtime import (
    MAX_CHANGED_PATHS,
    MAX_COMMITS,
    MAX_DIFF_BYTES,
    Capabilities,
    SourceIds,
    make_source,
    run_command,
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


def _transient_deletions(cwd: str, commits: tuple, known_paths: set) -> tuple:
    """Find paths deleted somewhere inside the commit range but absent from `known_paths`.

    A direct two-point diff nets a path that was added and later removed within the
    same range to *nothing*: the path exists at neither endpoint, so it never appears
    in `git diff merge_base..HEAD`. `test_delete_only_branch_lists_every_deleted_path`'s
    docstring states the underlying rule this collector must not violate: a file that
    was part of history inside the reviewed range must not vanish from the evidence.
    This walks each commit in the range oldest-first and keeps the last status seen per
    path, so a path whose last event was a delete is reported even when the net diff is
    silent about it.
    """
    if not commits:
        return ()
    last_status = {}
    # `commits` is newest-first (matching `git log`'s default order); walk it in
    # chronological order so "last event" means the most recent commit, not the first.
    for commit in reversed(commits):
        sha = commit["sha"]
        per_commit = run_command(
            git_argv("diff", "--name-status", "-z", "-M", "{0}^".format(sha), sha), cwd=cwd
        )
        if per_commit.exit_code != 0:
            continue
        for record in parse_name_status_z(per_commit.stdout):
            status = record["status"]
            if status[:1] in ("R", "C") and record["old_path"]:
                last_status.pop(record["old_path"], None)
            last_status[record["path"]] = status
    transient = []
    for path, status in last_status.items():
        if path not in known_paths and status[:1] == "D":
            transient.append(
                {"path": path, "status": status, "additions": 0, "deletions": 0, "binary": False}
            )
    return tuple(transient)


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
    worktree_dirty: bool
    limitations: tuple
    sources: tuple


def collect_git(
    capabilities: Capabilities,
    *,
    cwd: str,
    ids: SourceIds,
    max_diff_bytes: int = MAX_DIFF_BYTES,
) -> GitEvidence:
    """Collect literal local Git facts. No claim, cause or risk is produced."""
    limitations = list(capabilities.notes)
    if not capabilities.in_git_repo:
        return GitEvidence(
            None, None, None, None, None, (), (), "", False, False, tuple(limitations), ()
        )

    head = capabilities.head_sha
    sources = []
    commits = ()
    files = ()
    diff_text = ""
    diff_truncated = False

    if capabilities.merge_base:
        span = "{0}..HEAD".format(capabilities.merge_base)
        log = run_command(
            git_argv("log", "--format=%H%x1f%s", "--max-count={0}".format(MAX_COMMITS), span),
            cwd=cwd,
        )
        if log.exit_code == 0:
            parsed = []
            for line in log.stdout.splitlines():
                if "\x1f" in line:
                    sha, subject = line.split("\x1f", 1)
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

        numstat = run_command(
            git_argv("diff", "--numstat", "-z", "-M", capabilities.merge_base, "HEAD"), cwd=cwd
        )
        name_status = run_command(
            git_argv("diff", "--name-status", "-z", "-M", capabilities.merge_base, "HEAD"),
            cwd=cwd,
        )
        counts = parse_numstat_z(numstat.stdout) if numstat.exit_code == 0 else ()
        statuses = parse_name_status_z(name_status.stdout) if name_status.exit_code == 0 else ()
        status_by_path = {item["path"]: item["status"] for item in statuses}
        merged = []
        for item in counts[:MAX_CHANGED_PATHS]:
            merged.append(
                {
                    "path": item["path"],
                    "status": status_by_path.get(item["path"], "M"),
                    "additions": item["additions"],
                    "deletions": item["deletions"],
                    "binary": item["binary"],
                }
            )
        if len(counts) > MAX_CHANGED_PATHS:
            limitations.append("diff_truncated")
        remaining_capacity = MAX_CHANGED_PATHS - len(merged)
        if remaining_capacity > 0:
            known_paths = {item["path"] for item in merged}
            transient = _transient_deletions(cwd, commits, known_paths)
            merged.extend(transient[:remaining_capacity])
        files = tuple(merged)
        if files and all(item["binary"] for item in files):
            limitations.append("binary_only_diff")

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
            # `diff_source.content` is the scanned-and-truncated text; using anything
            # else here would let a redacted secret survive in `evidence.diff_text`
            # even though it was removed from the stored `Source`.
            diff_text = diff_source.content
            diff_truncated = diff.truncated or diff_source.status == "truncated"
            if diff_truncated and "diff_truncated" not in limitations:
                limitations.append("diff_truncated")
            sources.append(diff_source)

    status = run_command(git_argv("status", "--porcelain=v1", "-z"), cwd=cwd)
    worktree_dirty = status.exit_code == 0 and status.stdout.strip("\x00").strip() != ""

    # Pre-storage scanning happens inside make_source. Its verdicts are facts about
    # this acquisition, so they are merged into the evidence limitations rather than
    # left buried on individual source records.
    for source in sources:
        for code in source.limitations:
            if code not in limitations:
                limitations.append(code)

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
