"""Conformance tests for the shared invariant core.

Every humanize skill folder carries its own copy of references/invariants.md
so the folder stays portable. These tests keep the copies identical and keep
the required literals unparaphrased.
"""

import hashlib
import re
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


NEW_SKILLS = ("humanize-explanation", "humanize-comment", "humanize-review")

MARKER_BEGIN = "<!-- INVARIANT-CORE:BEGIN v1 -->"
MARKER_END = "<!-- INVARIANT-CORE:END v1 -->"


def _marked_block(skill: str) -> str:
    """Return the text between the invariant markers in a skill document."""

    text = (SKILLS_ROOT / skill / "SKILL.md").read_text(encoding="utf-8")
    before, marker, rest = text.partition(MARKER_BEGIN)
    if not marker:
        raise AssertionError(f"{skill}: missing {MARKER_BEGIN}")
    block, end_marker, _ = rest.partition(MARKER_END)
    if not end_marker:
        raise AssertionError(f"{skill}: missing {MARKER_END}")
    return block


class MarkedInvariantBlockTests(unittest.TestCase):
    """The three new skills carry the invariant core inline, not only by link.

    A reader who loads only SKILL.md must still see the core. The markers make
    the block mechanically extractable so drift is caught rather than argued.
    """

    def test_each_new_skill_has_exactly_one_marker_pair(self):
        for skill in NEW_SKILLS:
            with self.subTest(skill=skill):
                text = (SKILLS_ROOT / skill / "SKILL.md").read_text(
                    encoding="utf-8"
                )
                self.assertEqual(
                    text.count(MARKER_BEGIN), 1, f"{skill}: begin marker count"
                )
                self.assertEqual(
                    text.count(MARKER_END), 1, f"{skill}: end marker count"
                )
                self.assertLess(
                    text.index(MARKER_BEGIN),
                    text.index(MARKER_END),
                    f"{skill}: markers out of order",
                )

    def test_marked_blocks_are_byte_identical(self):
        digests = {
            skill: hashlib.sha256(_marked_block(skill).encode("utf-8")).hexdigest()
            for skill in NEW_SKILLS
        }
        self.assertEqual(
            len(set(digests.values())),
            1,
            f"marked invariant blocks diverged: {digests}",
        )

    def test_marked_block_normative_lines_appear_in_the_invariant_file(self):
        """Normative lines are the numbered invariants.

        The block also carries framing prose, which is not normative and is
        deliberately not required to appear in the reference file.
        """
        reference = (
            SKILLS_ROOT / NEW_SKILLS[0] / "references" / "invariants.md"
        ).read_text(encoding="utf-8")
        normative = [
            line.strip()
            for line in _marked_block(NEW_SKILLS[0]).splitlines()
            if re.match(r"^\d+\. ", line.strip())
        ]
        self.assertEqual(len(normative), 7, normative)
        for line in normative:
            with self.subTest(line=line):
                self.assertIn(line, reference)

    def test_marked_block_states_every_invariant_heading(self):
        block = _marked_block(NEW_SKILLS[0])
        for number in range(1, 8):
            with self.subTest(invariant=number):
                self.assertIn(f"{number}.", block)


class ShippedSkillMarkerDeferralTests(unittest.TestCase):
    """v1 deliberately leaves the two shipped skills unmarked.

    The design defers marker unification so this branch does not collide with
    the evidence branch's rewrite of both shipped documents.
    """

    def test_shipped_skills_carry_no_marker(self):
        for skill in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=skill):
                text = (SKILLS_ROOT / skill / "SKILL.md").read_text(
                    encoding="utf-8"
                )
                self.assertNotIn(MARKER_BEGIN, text)


class ExactLiteralContiguityTests(unittest.TestCase):
    """The required lines must be copyable, so they cannot be line-wrapped.

    A wrapped literal still reads correctly to a human but stops being the
    exact string a drafter is told to emit verbatim. Asserting the literal
    merely appears somewhere is not enough: the original defect was one
    wrapped occurrence sitting alongside a contiguous one, which any
    "appears at least once" check passes. Counting contiguous occurrences
    against whitespace-normalized ones catches a single wrapped copy.
    """

    def test_required_literals_are_never_wrapped_in_any_skill(self):
        paths = sorted(SKILLS_ROOT.glob("humanize-*/SKILL.md"))
        self.assertEqual(len(paths), 5, "expected five skills to check")
        for path in paths:
            text = path.read_text(encoding="utf-8")
            normalized = " ".join(text.split())
            for literal in REQUIRED_LITERALS:
                with self.subTest(skill=path.parent.name, literal=literal[:32]):
                    contiguous = text.count(literal)
                    total = normalized.count(literal)
                    self.assertGreaterEqual(
                        total,
                        1,
                        f"{path.parent.name}: literal missing entirely",
                    )
                    self.assertEqual(
                        contiguous,
                        total,
                        f"{path.parent.name}: {total - contiguous} of {total} "
                        f"occurrence(s) of {literal!r} are line-wrapped",
                    )


if __name__ == "__main__":
    unittest.main()
