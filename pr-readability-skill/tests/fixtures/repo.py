"""Deterministic temporary Git repositories for collector tests."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

FIXED_DATE = "2026-01-01T00:00:00+00:00"


def git_env(repo: Path) -> dict:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(repo.parent),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "Fixture Author",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture Author",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": FIXED_DATE,
        "GIT_COMMITTER_DATE": FIXED_DATE,
    }


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=git_env(repo),
        capture_output=True,
        check=True,
        text=True,
    )
    return completed.stdout


def write(repo: Path, relative: str, text: str) -> Path:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def build_repo(root: Path, *, base_branch: str = "main", feature_branch: str = "feature") -> Path:
    """One base commit on base_branch, one changed file on feature_branch."""
    repo = root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "--quiet", "--initial-branch", base_branch)
    git(repo, "remote", "add", "origin", "https://github.com/example-org/example-repo.git")
    write(repo, "app/service.py", "def handle():\n    return 1\n")
    git(repo, "add", "app/service.py")
    git(repo, "commit", "--quiet", "-m", "Add service handler")
    git(repo, "checkout", "--quiet", "-b", feature_branch)
    write(repo, "app/service.py", "def handle():\n    return 2\n")
    git(repo, "add", "app/service.py")
    git(repo, "commit", "--quiet", "-m", "Return 2 from service handler")
    return repo


def detach_head(repo: Path) -> str:
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "checkout", "--quiet", "--detach", head)
    return head


def build_unrelated_history_repo(root: Path) -> Path:
    """A branch with no merge base against main."""
    repo = build_repo(root / "unrelated")
    git(repo, "checkout", "--quiet", "--orphan", "orphan-branch")
    git(repo, "rm", "-rf", "--quiet", ".")
    write(repo, "other.txt", "unrelated\n")
    git(repo, "add", "other.txt")
    git(repo, "commit", "--quiet", "-m", "Unrelated root commit")
    return repo


def add_text_files(repo: Path, count: int, lines: int, prefix: str = "gen") -> None:
    for index in range(count):
        write(repo, "{0}/file_{1:03d}.txt".format(prefix, index), "line\n" * lines)
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "Add {0} generated files".format(count))


def add_named_file(repo: Path, name: str, text: str = "value = 1\n") -> None:
    """Commit one file whose name is used byte for byte.

    Git's `-z` output separates records with NUL and never quotes or escapes the
    path inside a record, so a path may legitimately contain any byte except NUL
    and `/` — a tab included. This builder exists so a collector can be tested
    against such a path in a real repository rather than against a hand-written
    string a parser test could quietly disagree with git about.
    """
    write(repo, name, text)
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "Add a file with an exact name")


def add_binary_file(repo: Path, name: str = "assets/logo.bin") -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(range(256)) * 4)
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "Add binary asset")


def rename_file(repo: Path, old: str, new: str) -> None:
    git(repo, "mv", old, new)
    git(repo, "commit", "--quiet", "-m", "Rename {0} to {1}".format(old, new))


def delete_file(repo: Path, path: str) -> None:
    git(repo, "rm", "--quiet", path)
    git(repo, "commit", "--quiet", "-m", "Delete {0}".format(path))


def stage_and_leave_dirty(repo: Path) -> None:
    write(repo, "app/service.py", "def handle():\n    return 3\n")
    git(repo, "add", "app/service.py")
    write(repo, "app/other.py", "unstaged\n")
