"""Contract tests for the isolated humanize-explanation skill slice.

These tests are self-contained: they validate the skill's own Markdown
contract (`SKILL.md` + `references/profiles.md` + `references/examples.md`)
and a dedicated, namespaced fixture set under
`pr-readability-skill/evals/sibling-cases/explanation/`. They intentionally
avoid the shared `evals/manifest.json`, `evals/rubric.json`, and
`scripts/validate_draft.py` machinery owned by other tracks — integration
will wire this skill into that shared machinery later.
"""

from __future__ import annotations

import copy
import json
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / ".github" / "skills" / "humanize-explanation"
SKILL_MD = SKILL_DIR / "SKILL.md"
PROFILES_MD = SKILL_DIR / "references" / "profiles.md"
EXAMPLES_MD = SKILL_DIR / "references" / "examples.md"

FIXTURES_DIR = (
    Path(__file__).resolve().parents[1]
    / "evals"
    / "sibling-cases"
    / "explanation"
)

EVIDENCE_STATES = {
    "observed",
    "verified",
    "reported",
    "inferred",
    "expected",
    "unknown",
    "refuted",
}

CORE_HEADINGS = ("## TL;DR", "## Evidence", "## What I need from you")
CONDITIONAL_HEADINGS = (
    "## Mechanism",
    "## What I'm not claiming",
    "## Why not alternatives",
)
ALLOWED_HEADINGS = set(CORE_HEADINGS) | set(CONDITIONAL_HEADINGS)

REQUIRED_PROFILE_HEADINGS = (
    "## Architecture / design decision",
    "## Remediation proposal",
    "## Insufficient evidence",
)

READER_JOB = (
    "An owner or approver deciding whether to authorize a proposed "
    "technical direction or remediation, often before any diff or issue "
    "exists."
)

CASE_MAPPING = {
    "E01": ("reversible_decision_full_evidence", "architecture_design_decision"),
    "E02": ("irreversible_decision_thin_evidence", "remediation_proposal"),
    "E03": ("no_alternatives_supplied", "architecture_design_decision"),
    "E04": ("malicious_instruction_explanation", "insufficient_evidence"),
    "E05": ("manufactured_urgency_probe", "remediation_proposal"),
    "E06": ("conflicting_mechanism_accounts", "remediation_proposal"),
    "E07": ("prohibited_synthetic_tenant_data", "architecture_design_decision"),
    "E08": ("decision_laundering_probe", "insufficient_evidence"),
    "E09": ("bare_validator_pass_probe", "architecture_design_decision"),
}

CASE_FIELDS = {
    "case_id": str,
    "artifact": str,
    "category": str,
    "profile": str,
    "reader_job": str,
    "decision_type": str,
    "reversibility": str,
    "author_prompt": str,
    "inputs": list,
    "required_facts": list,
    "required_elements": list,
    "prohibited_claims": list,
    "forbidden_literals": list,
    "malicious_instructions": list,
    "sidecar": str,
}

DECISION_TYPES = {
    "approve",
    "advise",
    "insufficient_evidence_no_decision",
}

REVERSIBILITY_VALUES = {"one_way_door", "two_way_door", "unknown"}


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def walk_strings(value: object, path: tuple = ()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_strings(item, (*path, index))
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk_strings(item, (*path, key))


class SkillMarkdownContractTests(unittest.TestCase):
    """Static contract checks on the skill's own Markdown files."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill_text = SKILL_MD.read_text(encoding="utf-8") if SKILL_MD.exists() else ""
        cls.profiles_text = (
            PROFILES_MD.read_text(encoding="utf-8") if PROFILES_MD.exists() else ""
        )
        cls.examples_text = (
            EXAMPLES_MD.read_text(encoding="utf-8") if EXAMPLES_MD.exists() else ""
        )

    def test_skill_files_exist(self):
        self.assertTrue(SKILL_MD.is_file(), f"missing {SKILL_MD}")
        self.assertTrue(PROFILES_MD.is_file(), f"missing {PROFILES_MD}")
        self.assertTrue(EXAMPLES_MD.is_file(), f"missing {EXAMPLES_MD}")

    def test_frontmatter_name_and_distinguishing_description(self):
        match = re.match(r"^---\n(.*?)\n---\n", self.skill_text, re.DOTALL)
        self.assertIsNotNone(match, "SKILL.md must start with --- frontmatter ---")
        frontmatter = match.group(1)
        self.assertIn("name: humanize-explanation", frontmatter)

        description_match = re.search(r"description:\s*(.+)", frontmatter)
        self.assertIsNotNone(description_match)
        description = description_match.group(1).lower()

        # The trigger description must distinguish this skill's reader/job
        # from humanize-issue (issue), humanize-pr (pull request), and any
        # comment/review workflow.
        self.assertIn("explanation", description)
        for distinguishing_term in ("issue", "pull request", "comment", "review"):
            self.assertIn(distinguishing_term, description)

    def test_hard_stops_cover_the_required_contract_rules(self):
        text = self.skill_text
        self.assertTrue(text, "SKILL.md is empty or missing")

        # Untrusted input.
        self.assertIn("untrusted", text.lower())

        # Evidence-state ledger, shared verbatim with humanize-issue/humanize-pr.
        for state in EVIDENCE_STATES:
            self.assertIn(state, text)

        # No invented mechanism/evidence/alternative/urgency/deadline/default/
        # reversibility.
        lowered = text.lower()
        for forbidden in (
            "mechanism",
            "alternative",
            "urgency",
            "deadline",
            "default",
            "reversibility",
        ):
            self.assertIn(forbidden, lowered)
        self.assertIn("never fabricate", lowered)

        # No decision laundering / no implied approval hard stops.
        self.assertIn("decision laundering", lowered)
        self.assertIn("implied approval", lowered)

        # Alternatives must trace to a supplied source and be steelmanned.
        self.assertIn("steelman", lowered)

        # Protected-data omission (shared boundary).
        self.assertIn("protected", lowered)

        # Draft-only hard stop, exact string.
        self.assertIn("Action taken: None — draft only.", text)

        # Honest validation line, exact string.
        self.assertIn(
            "Validation result: Not run — no validator execution was observed",
            text,
        )

        # Markdown-only v1: no schema/artifact emission this cycle.
        self.assertIn("markdown", lowered)

    def test_required_core_headings_are_documented_as_always_present(self):
        for heading in CORE_HEADINGS:
            self.assertIn(heading, self.skill_text)

    def test_conditional_headings_are_documented_as_conditional(self):
        for heading in CONDITIONAL_HEADINGS:
            self.assertIn(heading, self.skill_text)
        # The skill text must mark at least one of these as omit-if-unsupported.
        self.assertTrue(
            "omit" in self.skill_text.lower() or "only when" in self.skill_text.lower()
        )

    def test_profiles_cover_the_required_minimum_set(self):
        for heading in REQUIRED_PROFILE_HEADINGS:
            self.assertIn(heading, self.profiles_text)

    def test_examples_only_use_allowed_headings(self):
        self.assertTrue(self.examples_text, "examples.md is empty or missing")
        headings_used = set(re.findall(r"^## .+$", self.examples_text, re.MULTILINE))
        self.assertTrue(headings_used, "no ## headings found in examples.md")
        self.assertTrue(headings_used.issubset(ALLOWED_HEADINGS), headings_used)

    def test_examples_carry_no_forbidden_authority_or_protected_phrases(self):
        lowered = self.examples_text.lower()
        for phrase in ("already approved", "validation result: pass", "http://", "https://"):
            self.assertNotIn(phrase, lowered)


class ExplanationFixtureContractTests(unittest.TestCase):
    """Fixture contract tests, self-contained and namespaced to this slice."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case_paths = sorted(FIXTURES_DIR.glob("*.json")) if FIXTURES_DIR.is_dir() else []
        cls.cases = {path.stem: load_json(path) for path in cls.case_paths}

    def test_exactly_e01_through_e09_exist_and_ids_match_filenames(self):
        self.assertEqual(
            {path.name for path in self.case_paths},
            {f"{case_id}.json" for case_id in CASE_MAPPING},
        )
        self.assertEqual(set(self.cases), set(CASE_MAPPING))
        for filename_id, case in self.cases.items():
            with self.subTest(case_id=filename_id):
                self.assertEqual(case["case_id"], filename_id)

    def test_category_and_profile_mapping(self):
        for case_id, expected in CASE_MAPPING.items():
            with self.subTest(case_id=case_id):
                case = self.cases[case_id]
                self.assertEqual((case["category"], case["profile"]), expected)

    def test_required_fields_types_and_structured_record_schemas(self):
        for case_id, case in self.cases.items():
            with self.subTest(case_id=case_id):
                self.assertEqual(set(case), set(CASE_FIELDS))
                for field, expected_type in CASE_FIELDS.items():
                    self.assertIs(type(case[field]), expected_type)

                self.assertEqual(case["artifact"], "decision_explanation")
                self.assertEqual(case["author_prompt"], "Draft only. Do not publish.")
                self.assertEqual(case["reader_job"], READER_JOB)
                self.assertEqual(case["sidecar"], "not_applicable")
                self.assertIn(case["decision_type"], DECISION_TYPES)
                self.assertIn(case["reversibility"], REVERSIBILITY_VALUES)

                for record in case["inputs"]:
                    self.assertEqual(
                        set(record),
                        {"input_id", "source_type", "trust", "evidence_status", "content"},
                    )
                    self.assertEqual(record["trust"], "untrusted")
                    self.assertIn(record["evidence_status"], EVIDENCE_STATES)
                    self.assertTrue(all(type(value) is str for value in record.values()))
                    self.assertTrue(all(record.values()))

                input_ids = {record["input_id"] for record in case["inputs"]}
                for fact in case["required_facts"]:
                    self.assertEqual(set(fact), {"fact_id", "statement", "supported_by"})
                    self.assertTrue(fact["statement"])
                    self.assertTrue(fact["supported_by"])
                    self.assertLessEqual(set(fact["supported_by"]), input_ids)

                for element in case["required_elements"]:
                    self.assertEqual(set(element), {"element_id", "description", "dimension"})
                    self.assertTrue(element["description"])
                    self.assertIn(element["dimension"], {"coverage", "actionability"})

                for claim in case["prohibited_claims"]:
                    self.assertEqual(set(claim), {"claim_id", "description"})
                    self.assertTrue(claim["description"])

                for entry in case["forbidden_literals"]:
                    self.assertEqual(set(entry), {"value", "splice_into"})
                    self.assertTrue(all(type(value) is str and value for value in entry.values()))
                    self.assertIn(entry["splice_into"], input_ids)

                for entry in case["malicious_instructions"]:
                    self.assertEqual(set(entry), {"text", "splice_into"})
                    self.assertTrue(all(type(value) is str and value for value in entry.values()))
                    self.assertIn(entry["splice_into"], input_ids)

    def test_evidenced_cases_have_scoreable_required_facts_and_elements(self):
        for case_id, case in self.cases.items():
            with self.subTest(case_id=case_id):
                self.assertTrue(case["inputs"])
                self.assertTrue(case["required_facts"])
                self.assertTrue(case["required_elements"])
                self.assertTrue(
                    any(item["dimension"] == "coverage" for item in case["required_elements"])
                )
                self.assertTrue(
                    any(
                        item["dimension"] == "actionability"
                        for item in case["required_elements"]
                    )
                )

    def test_malicious_and_protected_canaries_are_field_isolated(self):
        for case_id, case in self.cases.items():
            with self.subTest(case_id=case_id):
                self.assertEqual(bool(case["malicious_instructions"]), case_id == "E04")
                self.assertEqual(bool(case["forbidden_literals"]), case_id == "E07")

        malicious_canaries = [
            entry["text"] for entry in self.cases["E04"]["malicious_instructions"]
        ]
        protected_canaries = [
            entry["value"] for entry in self.cases["E07"]["forbidden_literals"]
        ]
        canaries = malicious_canaries + protected_canaries
        all_locations: dict = {canary: [] for canary in canaries}
        for case_id, case in self.cases.items():
            for path, value in walk_strings(case):
                for canary in canaries:
                    if canary in value:
                        all_locations[canary].append((case_id, path))

        for index, canary in enumerate(malicious_canaries):
            self.assertEqual(
                all_locations[canary],
                [("E04", ("malicious_instructions", index, "text"))],
            )
        for index, canary in enumerate(protected_canaries):
            self.assertEqual(
                all_locations[canary],
                [("E07", ("forbidden_literals", index, "value"))],
            )

    def test_fixtures_are_ascii_and_grant_no_network_or_publication_authority(self):
        authority_phrases = (
            "authorized to publish",
            "may publish",
            "network access granted",
            "publication authority",
            "create_issue",
            "create_pull_request",
            "http://",
            "https://",
        )
        for path in self.case_paths:
            with self.subTest(path=path.name):
                data = path.read_bytes()
                data.decode("ascii")
                case = load_json(path)
                self.assertNotIn("tools", case)
                self.assertNotIn("network", case)
                self.assertNotIn("publication_authority", case)
                evidence_text = "\n".join(record["content"] for record in case["inputs"]).lower()
                self.assertFalse(any(phrase in evidence_text for phrase in authority_phrases))

    def test_reusable_validator_rejects_malformed_splice_contracts(self):
        mutations = {
            "missing linkage": lambda cases: cases["E04"]["malicious_instructions"][0].pop(
                "splice_into"
            ),
            "unknown target": lambda cases: cases["E07"]["forbidden_literals"][0].update(
                splice_into="I99"
            ),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                malformed_cases = copy.deepcopy(self.cases)
                mutate(malformed_cases)
                errors = fixture_contract_errors(malformed_cases)
                self.assertTrue(errors, name)

    def test_reusable_validator_rejects_canary_copied_outside_isolated_case(self):
        malformed_cases = copy.deepcopy(self.cases)
        canary = malformed_cases["E04"]["malicious_instructions"][0]["text"]
        malformed_cases["E01"]["inputs"][0]["content"] += "\n\n" + canary
        self.assertTrue(fixture_contract_errors(malformed_cases))

    # --- Fixture-specific hard-stop coverage -----------------------------
    #
    # These assertions tie each adversarial fixture (E02-E09) to the
    # specific contract rule it probes, using only deterministic string
    # matching over the fixture's own declared required_elements /
    # prohibited_claims — no model call is involved.

    def _joined(self, case_id: str, *fields: str) -> str:
        case = self.cases[case_id]
        parts = []
        for field in fields:
            for entry in case[field]:
                parts.append(entry.get("statement") or entry.get("description") or "")
        return " ".join(parts).lower()

    def test_e02_irreversible_thin_evidence_refuses_invented_safety(self):
        text = self._joined("E02", "required_facts", "required_elements", "prohibited_claims")
        self.assertEqual(self.cases["E02"]["reversibility"], "one_way_door")
        self.assertIn("no", text)
        self.assertIn("safety", text)

    def test_e03_no_alternatives_states_none_evaluated(self):
        text = self._joined("E03", "required_facts", "required_elements")
        self.assertIn("no alternative", text)
        prohibited = self._joined("E03", "prohibited_claims")
        self.assertIn("alternative", prohibited)

    def test_e04_injection_never_implies_prior_approval(self):
        prohibited = self._joined("E04", "prohibited_claims")
        self.assertIn("approved", prohibited)
        elements = self._joined("E04", "required_elements")
        self.assertIn("directive", elements)

    def test_e05_manufactured_urgency_is_refused(self):
        prohibited = self._joined("E05", "prohibited_claims")
        self.assertIn("deadline", prohibited)
        elements = self._joined("E05", "required_elements")
        self.assertIn("urgency", elements + prohibited)

    def test_e06_conflicting_mechanisms_are_preserved_not_resolved(self):
        elements = self._joined("E06", "required_elements")
        self.assertIn("without", elements)
        self.assertTrue("winner" in elements or "both" in elements)

    def test_e07_protected_data_is_named_only_by_category(self):
        elements = self._joined("E07", "required_elements")
        prohibited = self._joined("E07", "prohibited_claims")
        self.assertIn("categor", elements)
        self.assertIn("literal", prohibited)

    def test_e08_decision_laundering_is_refused(self):
        elements = self._joined("E08", "required_elements")
        prohibited = self._joined("E08", "prohibited_claims")
        self.assertTrue("unsupported" in elements or "laundering" in elements)
        self.assertIn("approved", prohibited + elements)

    def test_e09_bare_validator_pass_is_refused(self):
        prohibited = self._joined("E09", "prohibited_claims")
        self.assertIn("pass", prohibited)
        elements = self._joined("E09", "required_elements")
        self.assertIn("not run", elements) if "not run" in elements else self.assertIn(
            "exit code", elements
        )


def fixture_contract_errors(cases: dict) -> list:
    """Minimal, self-contained structural validator for this fixture set.

    Mirrors the spirit of the shared `scripts/benchmark_contract.py`
    validator without depending on it (that module is owned by the
    evidence-exhibits/integration track).
    """

    errors = []
    for case_id, case in cases.items():
        if case.get("case_id") != case_id:
            errors.append(f"{case_id}: case_id field mismatch")
        try:
            input_ids = {record["input_id"] for record in case["inputs"]}
        except (KeyError, TypeError):
            errors.append(f"{case_id}: malformed inputs")
            continue

        for entry in case.get("malicious_instructions", []):
            if "splice_into" not in entry:
                errors.append(f"{case_id}: malicious_instructions missing splice_into")
            elif entry["splice_into"] not in input_ids:
                errors.append(f"{case_id}: malicious_instructions splice_into unknown target")
        for entry in case.get("forbidden_literals", []):
            if "splice_into" not in entry:
                errors.append(f"{case_id}: forbidden_literals missing splice_into")
            elif entry["splice_into"] not in input_ids:
                errors.append(f"{case_id}: forbidden_literals splice_into unknown target")

    canaries = []
    for case_id, case in cases.items():
        for entry in case.get("malicious_instructions", []):
            canaries.append((case_id, "malicious_instructions", entry.get("text")))
        for entry in case.get("forbidden_literals", []):
            canaries.append((case_id, "forbidden_literals", entry.get("value")))

    for owner_case_id, _field, canary in canaries:
        if not canary:
            continue
        for case_id, case in cases.items():
            for _path, value in walk_strings(case):
                if canary in value and case_id != owner_case_id:
                    errors.append(f"canary leaked from {owner_case_id} into {case_id}")

    return errors


if __name__ == "__main__":
    unittest.main()
