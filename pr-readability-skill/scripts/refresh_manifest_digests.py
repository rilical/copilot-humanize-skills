#!/usr/bin/env python3
"""Refresh `evals/manifest.json` file digests from the bytes on disk.

The manifest pins every scored input, including this repository's own contract
script, so any edit to a pinned file makes the manifest stale by design. This
tool re-reads the pinned paths and rewrites only the `files` map, leaving
`scored_skill_digests` and `results_stale_reason` alone: those record what the
stored benchmark results actually scored, and silently re-pointing them would
make old results look current.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from benchmark_contract import HASH_PATHS, REPO_ROOT, sha256_file  # noqa: E402


MANIFEST = REPO_ROOT / "pr-readability-skill" / "evals" / "manifest.json"


def refresh() -> list:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    previous = manifest.get("files", {})
    updated = {
        relative_path: sha256_file(REPO_ROOT / relative_path)
        for relative_path in sorted(HASH_PATHS)
    }
    changed = [
        relative_path
        for relative_path in sorted(set(previous) | set(updated))
        if previous.get(relative_path) != updated.get(relative_path)
    ]
    manifest["files"] = updated
    MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return changed


def main() -> int:
    changed = refresh()
    if not changed:
        print("MANIFEST DIGESTS UNCHANGED")
        return 0
    for relative_path in changed:
        print(f"updated: {relative_path}")
    print(f"MANIFEST DIGESTS REFRESHED: {len(changed)} path(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
