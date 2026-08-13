"""Test support: runtime import path, fixture repositories, fake executables."""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNTIME_ROOT = REPO_ROOT / ".github" / "skill-runtime" / "humanize"
RUNTIME_DIR = RUNTIME_ROOT / "tools"
SCRIPTS_ROOT = REPO_ROOT / "pr-readability-skill" / "scripts"


def add_scripts_to_syspath() -> None:
    """Put the published validator's directory on sys.path exactly once.

    The validator is normally run as a subprocess, which is the right shape
    for an end-to-end test. A detector *contract* test needs something the
    subprocess cannot give: the same corpus pushed through both the runtime
    scanner and the validator's own functions, so a disagreement is
    reported as a disagreement rather than as an exit code.
    """
    path = str(SCRIPTS_ROOT)
    if path not in sys.path:
        sys.path.insert(0, path)


def add_runtime_to_syspath() -> None:
    """Put the runtime's parent directory on sys.path exactly once.

    The importable modules live in the `humanize_common` package, so what goes on
    sys.path is the directory that *contains* the package, never a directory full of
    generically named top-level modules.
    """
    path = str(RUNTIME_ROOT)
    if path not in sys.path:
        sys.path.insert(0, path)
