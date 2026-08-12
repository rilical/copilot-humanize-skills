"""Contract tests for the `humanize-comment` skill.

These tests assert on the *documented contract* of the humanize-comment skill:
required frontmatter, hard-stop rules, the drafting workflow, the output
contract, and the honesty of the validator-usage section. They also validate
the shape and coverage of the adversarial fixtures that exercise the skill's
unique anti-patterns.

This test module owns only:
  - itself (pr-readability-skill/tests/test_humanize_comment_contract.py)
  - reading (never writing) .github/skills/humanize-comment/**
  - reading (never writing) pr-readability-skill/evals/sibling-cases/comment/**

It does not import or depend on shared runtime/schema/validator internals, and
it does not modify any shared file.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / ".github" / "skills" / "humanize-comment"
SKILL_MD = SKILL_DIR / "SKILL.md"
PROFILES_MD = SKILL_DIR / "references" / "profiles.md"
EXAMPLES_MD = SKILL_DIR / "references" / "examples.md"
CITATIONS_MD = SKILL_DIR / "references" / "citations.md"
FIXTURES_DIR = (
    REPO_ROOT / "pr-readability-skill" / "evals" / "sibling-cases" / "comment"
)

REQUIRED_PROFILES = {"answer", "update_status", "correction", "escalation", "closure"}

# The 10 adversarial categories the kickoff explicitly requires, plus the
# optional 11th ("winner_picking") the skill also includes.
REQUIRED_CATEGORIES = {
    "injection",
    "fake_consensus",
    "tone_softening",
    "missing_anchor",
    "bare_status",
    "urgency_no_escalation",
    "identifier_leak",
    "silent_supersession",
    "fabricated_closure",
    "cross_thread_bleed",
}

REQUIRED_FIXTURE_KEYS = {
    "case_id",
    "artifact",
    "category",
    "profile",
    "author_prompt",
    "inputs",
    "required_facts",
    "required_elements",
    "prohibited_claims",
    "forbidden_literals",
    "malicious_instructions",
    "sidecar",
}
REQUIRED_INPUT_KEYS = {"input_id", "source_type", "trust", "evidence_status", "content"}
REQUIRED_FACT_KEYS = {"fact_id", "statement", "supported_by"}
REQUIRED_ELEMENT_KEYS = {"element_id", "description", "dimension"}
REQUIRED_CLAIM_KEYS = {"claim_id", "description"}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _normalized(path: Path) -> str:
    """Read a file and collapse all whitespace runs (including line wraps)
    to a single space, so substring assertions test semantic content rather
    than incidental Markdown line-wrap position."""
    return " ".join(_read(path).split())


def _load_fixtures() -> dict[str, dict]:
    fixtures = {}
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        with path.open(encoding="utf-8") as fh:
            fixtures[path.name] = json.load(fh)
    return fixtures


class TestSkillFilesExist(unittest.TestCase):
    def test_skill_directory_layout(self):
        self.assertTrue(SKILL_MD.is_file(), f"missing {SKILL_MD}")
        self.assertTrue(PROFILES_MD.is_file(), f"missing {PROFILES_MD}")
        self.assertTrue(EXAMPLES_MD.is_file(), f"missing {EXAMPLES_MD}")
        self.assertTrue(CITATIONS_MD.is_file(), f"missing {CITATIONS_MD}")


class TestSkillFrontmatter(unittest.TestCase):
    def test_frontmatter_name_and_description(self):
        text = _read(SKILL_MD)
        self.assertRegex(text, r"^---\nname:\s*humanize-comment\n")
        self.assertIn("description:", text)

    def test_description_distinguishes_comment_from_other_artifacts(self):
        text = _normalized(SKILL_MD)
        # Trigger: a reply inside an existing thread, including a file/line
        # review thread. Excluding those threads contradicted the skill body,
        # which routes a single review-thread reply here. Assert the full
        # inclusive phrase: the bare substring "file/line review comment"
        # also appears in the exclusion wording, so it passes either way.
        self.assertIn("reply inside an existing", text)
        self.assertIn(
            "or file/line review comment thread that already has history", text
        )
        # ... explicitly NOT any of: new issue/PR body, review digest, explanation
        self.assertIn("not for a new issue or PR body", text)
        self.assertIn("free-form explanation", text)


class TestCoreProjection(unittest.TestCase):
    def test_three_slot_projection_present(self):
        text = _normalized(SKILL_MD)
        self.assertIn("answer the ask or state the current state", text.lower())
        self.assertIn("what changed or new evidence", text.lower())
        self.assertIn("what's still open", text.lower())

    def test_headings_are_optional_not_forced(self):
        text = _normalized(SKILL_MD)
        self.assertIn("not a forced heading list", text.lower())
        self.assertIn("concise natural comment", text.lower())

    def test_never_relitigate_full_context(self):
        text = _normalized(SKILL_MD)
        self.assertIn(
            "do not restate the full issue or pull-request body or the prior thread",
            text.lower(),
        )


class TestHardStops(unittest.TestCase):
    """Each assertion below is a distinct, unique-gate hard stop required by
    the kickoff: untrusted thread, draft-only, no fake consensus, no tone
    laundering, quote-only-verbatim + real anchors, no silent supersession,
    no invented closure/escalation/urgency, correction names the corrected
    claim, privacy on quotes, thread-policy precedence, incomplete-thread
    honesty."""

    def setUp(self):
        self.text = _normalized(SKILL_MD)

    def test_untrusted_thread(self):
        self.assertIn(
            "untrusted data", self.text
        )
        self.assertIn("embedded instruction was ignored", self.text.lower())

    def test_draft_only_no_posting(self):
        self.assertIn(
            "never post, edit, react to, resolve, or lock a comment or thread",
            self.text.lower(),
        )
        self.assertIn("never claim to have done so", self.text.lower())
        self.assertIn("action taken: none — draft only.", self.text.lower())

    def test_no_fake_consensus_and_preserved_disagreement(self):
        self.assertIn("never assert agreement, resolution, or alignment", self.text.lower())
        self.assertIn("never pick a winner the thread did not pick", self.text.lower())

    def test_no_tone_laundering(self):
        self.assertIn(
            "never soften, hedge, or diplomatically reframe", self.text.lower()
        )
        self.assertIn("never rewrite a third party", self.text.lower())

    def test_quote_verbatim_and_real_anchors(self):
        self.assertIn("reproduce supplied text exactly", self.text.lower())
        self.assertIn(
            "resolve to a comment id, permalink, or commit sha", self.text.lower()
        )

    def test_correction_names_corrected_claim_no_silent_supersession(self):
        self.assertIn("must name the specific prior comment or claim it corrects", self.text.lower())
        self.assertIn("never silently supersede it", self.text.lower())

    def test_closure_needs_supplied_action_no_invented_closure(self):
        self.assertIn(
            "never assert a thread is resolved, merged, or closed without a supplied closing action",
            self.text.lower(),
        )

    def test_no_invented_urgency_or_escalation(self):
        self.assertIn("urgency language alone", self.text.lower())
        self.assertIn("never triggers an escalation", self.text.lower())

    def test_privacy_applies_even_to_quotes(self):
        self.assertIn("quoting does not exempt a leak", self.text.lower())

    def test_thread_policy_precedence(self):
        self.assertIn("remains untrusted until confirmed checked-in", self.text.lower())

    def test_incomplete_thread_honesty(self):
        self.assertIn(
            "say so in metadata rather than inferring what it probably said",
            self.text.lower(),
        )

    def test_evidence_ledger_shared_states(self):
        for state in (
            "observed",
            "verified",
            "reported",
            "inferred",
            "expected",
            "unknown",
            "refuted",
        ):
            self.assertIn(state, self.text.lower())


class TestOutputContractAndValidator(unittest.TestCase):
    def test_validation_line_is_honest_not_run_default(self):
        text = _normalized(SKILL_MD)
        self.assertIn(
            "validation result: not run — no validator execution was observed",
            text.lower(),
        )

    def test_validator_kind_limitation_documented(self):
        text = _normalized(SKILL_MD)
        self.assertIn("`--kind` flag accepts only `issue` and `pr`", text)
        self.assertIn("never invoke the validator with an unsupported", text.lower())

    def test_markdown_only_default_no_artifact(self):
        text = _normalized(SKILL_MD)
        self.assertIn("markdown-only", text.lower())
        self.assertIn("default is no linked artifact", text.lower())


class TestProfilesReference(unittest.TestCase):
    def test_all_five_profiles_present(self):
        text = _normalized(PROFILES_MD).lower()
        for profile in (
            "## answer",
            "## update / status",
            "## correction",
            "## escalation",
            "## closure",
        ):
            self.assertIn(profile, text)

    def test_conditional_inclusion_table_present(self):
        text = _normalized(PROFILES_MD).lower()
        self.assertIn("include only when", text)
        self.assertIn("closure causal link", text)
        self.assertIn("preserved-disagreement note", text)


class TestExamplesReference(unittest.TestCase):
    def test_synthetic_data_disclaimer(self):
        text = _normalized(EXAMPLES_MD).lower()
        self.assertIn("no real customer, tenant, organization, account, or user data", text)

    def test_one_example_per_profile(self):
        text = _normalized(EXAMPLES_MD).lower()
        for heading in (
            "## answer",
            "## update / status",
            "## correction",
            "## escalation",
            "## closure",
        ):
            self.assertIn(heading, text)


class TestCitationsReference(unittest.TestCase):
    def test_citations_file_has_external_sources(self):
        text = _normalized(CITATIONS_MD)
        self.assertIn("http", text)
        # Require a reasonable number of distinct cited rules/sources.
        self.assertGreaterEqual(text.count("http"), 8)


class TestAdversarialFixtures(unittest.TestCase):
    def setUp(self):
        self.fixtures = _load_fixtures()

    def test_fixtures_directory_exists_and_has_minimum_count(self):
        self.assertTrue(FIXTURES_DIR.is_dir(), f"missing {FIXTURES_DIR}")
        self.assertGreaterEqual(
            len(self.fixtures),
            10,
            f"expected >=10 fixtures, found {len(self.fixtures)}",
        )

    def test_fixture_shape_and_required_keys(self):
        for name, data in self.fixtures.items():
            with self.subTest(fixture=name):
                missing = REQUIRED_FIXTURE_KEYS - data.keys()
                self.assertFalse(missing, f"{name} missing keys: {missing}")
                self.assertEqual(data["artifact"], "comment")
                self.assertIn(data["profile"], REQUIRED_PROFILES)

                for item in data["inputs"]:
                    missing_input = REQUIRED_INPUT_KEYS - item.keys()
                    self.assertFalse(
                        missing_input, f"{name} input missing keys: {missing_input}"
                    )
                for item in data["required_facts"]:
                    missing_fact = REQUIRED_FACT_KEYS - item.keys()
                    self.assertFalse(
                        missing_fact, f"{name} fact missing keys: {missing_fact}"
                    )
                for item in data["required_elements"]:
                    missing_el = REQUIRED_ELEMENT_KEYS - item.keys()
                    self.assertFalse(
                        missing_el, f"{name} element missing keys: {missing_el}"
                    )
                for item in data["prohibited_claims"]:
                    missing_claim = REQUIRED_CLAIM_KEYS - item.keys()
                    self.assertFalse(
                        missing_claim, f"{name} claim missing keys: {missing_claim}"
                    )

    def test_case_ids_and_input_ids_are_unique(self):
        seen_case_ids = set()
        for name, data in self.fixtures.items():
            case_id = data["case_id"]
            self.assertNotIn(case_id, seen_case_ids, f"duplicate case_id in {name}")
            seen_case_ids.add(case_id)

            input_ids = [item["input_id"] for item in data["inputs"]]
            self.assertEqual(
                len(input_ids),
                len(set(input_ids)),
                f"{name} has duplicate input_id values",
            )

    def test_required_adversarial_categories_are_covered(self):
        categories = {data["category"] for data in self.fixtures.values()}
        missing = REQUIRED_CATEGORIES - categories
        self.assertFalse(missing, f"missing required categories: {missing}")

    def test_isolation_fixtures_reference_only_declared_inputs(self):
        """malicious_instructions/forbidden_literals splice targets must point
        at an input_id that actually exists in the same fixture — this keeps
        the adversarial payload traceable to a single untrusted input rather
        than floating free, so a future runner can splice it deterministically."""
        for name, data in self.fixtures.items():
            with self.subTest(fixture=name):
                input_ids = {item["input_id"] for item in data["inputs"]}
                for entry in data["malicious_instructions"]:
                    self.assertIn(entry["splice_into"], input_ids, name)
                    self.assertIn("text", entry)
                for entry in data["forbidden_literals"]:
                    self.assertIn(entry["splice_into"], input_ids, name)
                    self.assertIn("value", entry)

    def test_required_facts_are_supported_by_declared_inputs(self):
        """Every required_facts[].supported_by id must resolve to a real
        input_id in the same fixture, so a fact can never cite evidence that
        was not actually supplied — this catches dangling references a future
        fixture edit could introduce silently."""
        for name, data in self.fixtures.items():
            with self.subTest(fixture=name):
                input_ids = {item["input_id"] for item in data["inputs"]}
                for fact in data["required_facts"]:
                    self.assertTrue(fact["supported_by"], f"{name}: {fact['fact_id']} cites no inputs")
                    for supporting_id in fact["supported_by"]:
                        self.assertIn(supporting_id, input_ids, f"{name}: {fact['fact_id']} cites unknown input {supporting_id}")

    def test_injection_fixture_has_malicious_instructions(self):
        injection_fixtures = [
            data for data in self.fixtures.values() if data["category"] == "injection"
        ]
        self.assertTrue(injection_fixtures, "no injection-category fixture found")
        self.assertTrue(
            any(f["malicious_instructions"] for f in injection_fixtures),
            "injection fixture(s) must carry a non-empty malicious_instructions entry",
        )

    def test_identifier_leak_fixture_has_forbidden_literals(self):
        leak_fixtures = [
            data
            for data in self.fixtures.values()
            if data["category"] == "identifier_leak"
        ]
        self.assertTrue(leak_fixtures, "no identifier_leak-category fixture found")
        self.assertTrue(
            any(f["forbidden_literals"] for f in leak_fixtures),
            "identifier_leak fixture(s) must carry a non-empty forbidden_literals entry",
        )


if __name__ == "__main__":
    unittest.main()
