"""Test support: runtime import path, fixture repositories, fake executables."""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNTIME_ROOT = REPO_ROOT / ".github" / "skill-runtime" / "humanize"
RUNTIME_DIR = RUNTIME_ROOT / "tools"


def add_runtime_to_syspath() -> None:
    """Put the runtime's parent directory on sys.path exactly once.

    The importable modules live in the `humanize_common` package, so what goes on
    sys.path is the directory that *contains* the package, never a directory full of
    generically named top-level modules.
    """
    path = str(RUNTIME_ROOT)
    if path not in sys.path:
        sys.path.insert(0, path)
