"""The demo READMEs promise a result; run the command they actually print.

A README that documents a command and an expected exit status is a claim.
These tests execute the printed command so the claim cannot quietly rot.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent

DEMOS = ("evidence-exhibits", "two-audience")


def _documented_command(demo: str) -> list[str]:
    """Extract the validate_draft.py invocation printed in a demo README."""

    text = (ROOT / "demo" / demo / "README.md").read_text(encoding="utf-8")
    match = re.search(
        r"```bash\n(python3 pr-readability-skill/scripts/validate_draft\.py.*?)\n```",
        text,
        re.S,
    )
    if match is None:
        raise AssertionError(f"{demo}: README prints no validator command")
    command = match.group(1).replace("\\\n", " ")
    parts = command.split()
    assert parts[0] == "python3"
    return [sys.executable, *parts[1:]]


class DocumentedDemoCommandTests(unittest.TestCase):
    def test_documented_command_passes(self):
        for demo in DEMOS:
            with self.subTest(demo=demo):
                result = subprocess.run(
                    _documented_command(demo),
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                )
                self.assertIn(
                    '"status": "PASS"',
                    result.stdout,
                    f"{demo}: documented command did not PASS: {result.stdout}",
                )
                self.assertEqual(
                    result.returncode, 0, f"{demo}: documented command exited nonzero"
                )


if __name__ == "__main__":
    unittest.main()
