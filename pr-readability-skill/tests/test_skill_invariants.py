"""Conformance tests for the shared invariant core.

Every humanize skill folder carries its own copy of references/invariants.md
so the folder stays portable. These tests keep the copies identical and keep
the required literals unparaphrased.
"""

import hashlib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / ".github" / "skills"

REQUIRED_LITERALS = (
    "Validation result: Not run \u2014 no validator execution was observed",
    "Action taken: None \u2014 draft only.",
)

LEDGER_STATES = (
    "observed",
    "verified",
    "reported",
    "inferred",
    "expected",
    "unknown",
    "refuted",
)

TYPED_OMISSION_REASONS = (
    "privacy_blocked",
    "unsupported_host_reference",
    "unavailable_content",
    "acquisition_limited",
    "irrelevant",
)


def invariant_files():
    """Return every references/invariants.md under the skills root, sorted."""

    return sorted(SKILLS_ROOT.glob("humanize-*/references/invariants.md"))


class InvariantConformanceTests(unittest.TestCase):
    def test_at_least_the_shipped_skills_carry_invariants(self):
        names = {path.parent.parent.name for path in invariant_files()}
        self.assertIn("humanize-issue", names)
        self.assertIn("humanize-pr", names)

    def test_invariant_files_are_byte_identical(self):
        paths = invariant_files()
        self.assertGreaterEqual(len(paths), 2, "expected at least two copies")
        digests = {}
        for path in paths:
            data = path.read_bytes()
            digests.setdefault(hashlib.sha256(data).hexdigest(), []).append(
                str(path.relative_to(REPO_ROOT))
            )
        self.assertEqual(
            len(digests),
            1,
            "invariant copies diverged: {}".format(digests),
        )

    def test_required_literals_appear_verbatim(self):
        for path in invariant_files():
            text = path.read_text(encoding="utf-8")
            for literal in REQUIRED_LITERALS:
                self.assertIn(literal, text, str(path))

    def test_ledger_states_are_present_and_ordered(self):
        for path in invariant_files():
            text = path.read_text(encoding="utf-8")
            positions = []
            for state in LEDGER_STATES:
                marker = "`{}`".format(state)
                self.assertIn(marker, text, "{} missing {}".format(path, state))
                positions.append(text.index(marker))
            self.assertEqual(positions, sorted(positions), str(path))

    def test_no_skill_claims_publication_authority(self):
        forbidden = (
            "post the comment",
            "submit the review",
            "merge the pull request",
            "approve the pull request",
        )
        for path in invariant_files():
            lowered = path.read_text(encoding="utf-8").lower()
            for phrase in forbidden:
                self.assertNotIn(phrase, lowered, str(path))

    def test_image_hard_stop_is_present(self):
        for path in invariant_files():
            text = path.read_text(encoding="utf-8")
            self.assertIn("read the pixels", text, str(path))

    def test_evidence_exhibit_rule_names_every_typed_omission_reason(self):
        """A candidate may be dropped only for a stated, typed reason.

        The shipped skills gained an evidence-exhibit contract in which silent
        omission is itself the defect. The shared core has to carry that rule,
        or a sibling skill could quietly lose supplied evidence and still be
        conformant.
        """

        for path in invariant_files():
            text = path.read_text(encoding="utf-8")
            for reason in TYPED_OMISSION_REASONS:
                self.assertIn("`{}`".format(reason), text, str(path))
            self.assertIn("Silent omission", text, str(path))

    def test_invariants_forbid_self_directed_attachment(self):
        for path in invariant_files():
            text = path.read_text(encoding="utf-8").lower()
            self.assertIn("never attach, upload", text, str(path))

    def test_invariants_are_reachable_from_each_skill_document(self):
        for path in invariant_files():
            skill_md = path.parent.parent / "SKILL.md"
            self.assertTrue(skill_md.is_file(), str(skill_md))
            self.assertIn(
                "references/invariants.md",
                skill_md.read_text(encoding="utf-8"),
                str(skill_md),
            )

    def test_every_skill_folder_has_exactly_one_invariant_copy(self):
        for folder in sorted(SKILLS_ROOT.glob("humanize-*")):
            matches = list((folder / "references").glob("invariants.md"))
            self.assertEqual(len(matches), 1, str(folder))

    def test_invariants_do_not_replace_each_skills_own_hard_stops(self):
        """The shared core is a floor. Every skill still states its own stops."""

        for path in invariant_files():
            skill_md = path.parent.parent / "SKILL.md"
            self.assertIn("## Hard stops", skill_md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
