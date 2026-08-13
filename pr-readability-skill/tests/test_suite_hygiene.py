"""Checks on the test suite itself.

A test that never runs is worse than a missing test, because the suite
reports success either way. These guard the ways this suite has actually
lost coverage silently.
"""

import pathlib
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent

MAIN_BLOCK = "if __name__ =="


def test_modules():
    return sorted(TESTS_DIR.glob("test_*.py"))


class MainBlockPlacementTests(unittest.TestCase):
    """`unittest.main()` must be the last statement in a test module.

    Python executes a module top to bottom, so any test class defined
    below the `__main__` block is not yet registered when `unittest.main()`
    collects tests. Running that module directly then silently reports a
    subset as a pass. Discovery imports the module instead of executing it,
    so the loss is invisible in CI.
    """

    def test_no_definitions_follow_the_main_block(self):
        self.assertTrue(test_modules(), "expected to find test modules")
        for path in test_modules():
            lines = path.read_text(encoding="utf-8").splitlines()
            index = next(
                (i for i, line in enumerate(lines) if line.startswith(MAIN_BLOCK)),
                None,
            )
            if index is None:
                continue
            trailing = [
                (number, line)
                for number, line in enumerate(lines[index + 1 :], start=index + 2)
                if line.startswith("class ") or line.startswith("def ")
            ]
            with self.subTest(module=path.name):
                self.assertEqual(
                    trailing,
                    [],
                    f"{path.name}: {len(trailing)} definition(s) after the "
                    f"__main__ block at line {index + 1} will not run under "
                    f"`python3 {path.name}`; move the block to the end. "
                    f"First: line {trailing[0][0]}" if trailing else "",
                )


if __name__ == "__main__":
    unittest.main()
