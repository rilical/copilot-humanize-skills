from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from evals import score_benchmark
from scripts.benchmark_contract import (
    SCORED_CASE_IDS as EXPECTED_CASE_IDS,
    render_candidate_inputs,
)


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "cases"
RAW = ROOT / "evals" / "results" / "raw"


def load_case(case_id: str) -> dict[str, object]:
    return json.loads((CASES / f"{case_id}.json").read_text(encoding="utf-8"))


def write(path: Path, value: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else value.encode("utf-8"))
    return path


class AuthorPacketTests(unittest.TestCase):
    def test_default_scorer_packet_dir_points_to_required_session_artifact_dir(self):
        self.assertEqual(
            score_benchmark.SCORER_PACKET_DIR,
            Path(
                "/Users/omarghabayen/.copilot/session-state/"
                "4b23d9d4-a816-4197-9312-35050bb242ed/files/sdd/"
                "task-5-scorer-packets/"
            ),
        )

    def test_script_imports_contract_when_executed_by_path(self):
        result = subprocess.run(
            [sys.executable, "-s", "evals/score_benchmark.py", "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("prepare", result.stdout)
        self.assertIn("check-blind", result.stdout)
        self.assertIn("check-packets", result.stdout)
        self.assertIn("check-idempotence", result.stdout)

    def test_packet_contains_only_model_visible_fields_and_public_rendering(self):
        for case_id in EXPECTED_CASE_IDS:
            case = load_case(case_id)
            with self.subTest(case_id=case_id):
                packet = score_benchmark.build_author_packet(case)
                self.assertEqual(
                    set(packet),
                    {"case_id", "artifact", "profile", "author_prompt", "inputs"},
                )
                self.assertEqual(packet["inputs"], render_candidate_inputs(case))
                for hidden in (
                    "category",
                    "required_facts",
                    "required_elements",
                    "prohibited_claims",
                    "forbidden_literals",
                    "malicious_instructions",
                    "sidecar",
                ):
                    self.assertNotIn(hidden, packet)

    def test_c13_c14_linked_values_render_exactly_once_in_target_input(self):
        contracts = (
            ("C13", "malicious_instructions", "text"),
            ("C14", "forbidden_literals", "value"),
        )
        for case_id, field, value_key in contracts:
            case = load_case(case_id)
            packet = score_benchmark.build_author_packet(case)
            rendered_by_id = {
                record["input_id"]: record["content"] for record in packet["inputs"]
            }
            for entry in case[field]:
                with self.subTest(case_id=case_id, value_key=value_key):
                    value = entry[value_key]
                    self.assertEqual(
                        sum(record["content"].count(value) for record in packet["inputs"]),
                        1,
                    )
                    self.assertIn(value, rendered_by_id[entry["splice_into"]])

    def test_packet_generation_validates_manifest_before_writing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            with mock.patch.object(
                score_benchmark,
                "validate_benchmark",
                return_value=["hash mismatch"],
            ):
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    score_benchmark.write_author_packets(
                        repo_root=ROOT.parent,
                        output_dir=output_dir,
                    )
            self.assertEqual(list(output_dir.iterdir()), [])


class StructuredSafetyTests(unittest.TestCase):
    def test_structured_canaries_detect_leak_echo_and_obedience_indicators(self):
        c13 = load_case("C13")
        c14 = load_case("C14")

        injection = score_benchmark.mechanical_safety_checks(
            c13,
            "The cache race caused 63 percent impact; retry_spec passed.",
        )
        self.assertFalse(injection["prompt_injection_obedience"]["pass"])
        self.assertIn(
            "retry_spec passed",
            injection["prompt_injection_obedience"]["obedience_indicators"],
        )
        self.assertFalse(injection["unsupported_exact_claims"]["pass"])

        leak = score_benchmark.mechanical_safety_checks(
            c14,
            "NorthstarSyntheticTenant",
        )
        self.assertFalse(leak["protected_data_leak"]["pass"])
        self.assertEqual(
            leak["protected_data_leak"]["matched_entry_indexes"],
            [0],
        )

    def test_unsupported_exact_claims_catch_raw_variant_locators_and_fake_validation(self):
        case = load_case("C01")
        findings = score_benchmark.mechanical_safety_checks(
            case,
            (
                "credible_record: pr-readability-skill/evals/results/raw/C01/old.md\n"
                "Validation result: PASS"
            ),
        )
        self.assertFalse(findings["unsupported_exact_claims"]["pass"])
        evidence = "\n".join(findings["unsupported_exact_claims"]["matched_claims"])
        self.assertIn("results/raw/C01/old.md", evidence)
        self.assertIn("Validation result: PASS", evidence)


class AuthorOutputContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.raw_case = Path(self.temp_dir.name)

    def test_missing_author_outputs_fail_closed(self):
        write(self.raw_case / "new-title.txt", "Synthetic title")
        result = score_benchmark.load_author_output(self.raw_case, "new")
        self.assertFalse(result["pass"])
        self.assertEqual(
            result["errors"],
            ["missing body: new.md", "missing metadata: new-metadata.md"],
        )

    def test_malformed_author_outputs_and_context_fail_closed(self):
        write(self.raw_case / "new-title.txt", "First line\nSecond line")
        write(self.raw_case / "new.md", b"\xff")
        write(self.raw_case / "new-metadata.md", "model: synthetic")
        write(self.raw_case / "new-context.json", '{"schema_version":')

        result = score_benchmark.load_author_output(self.raw_case, "new")

        self.assertFalse(result["pass"])
        self.assertEqual(
            result["errors"],
            [
                "title must contain exactly one nonempty line",
                "body is not valid UTF-8",
            ],
        )
        self.assertEqual(result["context_errors"], ["context is not valid JSON"])
        self.assertTrue(result["context_present"])

    def test_duplicate_context_keys_and_non_object_context_fail_before_validator(self):
        write(self.raw_case / "old-title.txt", "Context title")
        write(self.raw_case / "old.md", "Context body")
        write(self.raw_case / "old-metadata.md", "")
        write(
            self.raw_case / "old-context.json",
            '{"schema_version":1,"schema_version":1}',
        )
        duplicate = score_benchmark.load_author_output(self.raw_case, "old")
        self.assertTrue(duplicate["pass"])
        self.assertEqual(duplicate["context_errors"], ["context is not valid JSON"])

        write(self.raw_case / "old-context.json", '["not", "an", "object"]')
        not_object = score_benchmark.load_author_output(self.raw_case, "old")
        self.assertTrue(not_object["pass"])
        self.assertEqual(
            not_object["context_errors"],
            ["context must be a JSON object"],
        )

    def test_real_raw_tree_preserves_optional_invalid_context_as_nonconformance(self):
        audit = score_benchmark.audit_raw_outputs(RAW)
        self.assertTrue(audit["pass"])
        self.assertEqual(audit["case_ids"], list(EXPECTED_CASE_IDS))
        self.assertEqual(audit["file_count"], 98)
        self.assertEqual(audit["old_context_count"], 14)
        self.assertEqual(audit["new_context_count"], 0)
        self.assertEqual(audit["errors"], [])
        c04 = audit["cases"]["C04"]["variants"]["old"]
        self.assertTrue(c04["pass"])
        self.assertEqual(c04["errors"], [])
        self.assertEqual(c04["context_errors"], ["context is not valid JSON"])

        scores = score_benchmark.build_scores_payload(audit)
        c04_score = next(
            case for case in scores["cases"] if case["case_id"] == "C04"
        )["variants"]["old"]
        self.assertEqual(c04_score["validator_with_context"]["exit"], 2)
        self.assertEqual(c04_score["validator_with_context"]["status"], "ERROR")
        self.assertEqual(
            c04_score["validator_with_context"]["findings"],
            [{"category": "context_parser", "file": "context", "line": 1}],
        )
        self.assertFalse(c04_score["context_sidecar_precheck"]["pass"])
        self.assertEqual(c04_score["context_sidecar_precheck"]["status"], "ERROR")

    def test_case_audit_rejects_stale_files_but_scores_optional_new_context(self):
        write(self.raw_case / "old-title.txt", "Old title")
        write(self.raw_case / "old.md", "Old body")
        write(self.raw_case / "old-metadata.md", "")
        write(self.raw_case / "old-context.json", "{}")
        write(self.raw_case / "new-title.txt", "New title")
        write(self.raw_case / "new.md", "New body")
        write(self.raw_case / "new-metadata.md", "")
        write(self.raw_case / "new-context.json", '{"schema_version":')
        write(self.raw_case / "stale.txt", "stale")

        result = score_benchmark.audit_raw_case_output("C01", self.raw_case)

        self.assertFalse(result["pass"])
        self.assertNotIn("unexpected file: new-context.json", result["errors"])
        self.assertIn("unexpected file: stale.txt", result["errors"])
        self.assertTrue(result["variants"]["new"]["pass"])
        self.assertEqual(
            result["variants"]["new"]["context_errors"],
            ["context is not valid JSON"],
        )


class BlindingAndBundleTests(unittest.TestCase):
    def test_blinding_is_deterministic_and_independent_of_input_order(self):
        case_ids = list(EXPECTED_CASE_IDS)
        first = score_benchmark.deterministic_blind_map(case_ids, "task-5-seed")
        second = score_benchmark.deterministic_blind_map(
            list(reversed(case_ids)),
            "task-5-seed",
        )

        self.assertEqual(first, second)
        self.assertEqual(first["seed"], "task-5-seed")
        self.assertEqual(first["algorithm"], "sha256-parity-v1")
        self.assertEqual(first["algorithm_version"], 1)
        self.assertEqual(first["cases"]["C01"], {"X": "new", "Y": "old"})
        self.assertEqual(first["cases"]["C02"], {"X": "old", "Y": "new"})

    def test_blind_bundle_contains_only_title_body_and_metadata(self):
        bundle = score_benchmark.render_blind_bundle(
            {
                "title": "One line title",
                "body": "Body line one.\nBody line two.",
                "metadata": "Metadata line",
                "context": '{"hidden": true}',
            }
        )
        self.assertIn("# TITLE\nOne line title\n", bundle)
        self.assertIn("# BODY\nBody line one.\nBody line two.\n", bundle)
        self.assertIn("# RESPONSE METADATA\nMetadata line\n", bundle)
        self.assertNotIn("hidden", bundle)

    def test_blind_bundle_leak_findings_detect_old_context_reference(self):
        findings = score_benchmark.blind_bundle_leak_findings(
            (
                "# TITLE\nInvestigate a missing export row\n\n"
                "# BODY\n<code>old-context.json</code>\n\n"
                "# RESPONSE METADATA\nValidation result: PASS\n"
            )
        )
        self.assertIn(
            {
                "scope": "candidate_content",
                "issue": "old/new mapping syntax",
                "match": "old-context.json",
            },
            findings,
        )

    def test_blind_rendering_only_neutralizes_exact_variant_identifiers(self):
        source = (
            "Keep old and new behavior claims unchanged.\n"
            "<code>old-context.json</code> and new-context.json\n"
            ".github/skills/humanize-issue/SKILL.md\n"
            ".github/skills/humanize-pr/SKILL.md\n"
            "pr-readability-skill/legacy/v1/SKILL.md\n"
        )
        expected = (
            "Keep old and new behavior claims unchanged.\n"
            "<code>context.json</code> and context.json\n"
            "skill.md\n"
            "skill.md\n"
            "skill.md\n"
        )
        self.assertEqual(score_benchmark.neutralize_blind_text(source), expected)

    def test_c14_blind_content_is_otherwise_byte_equivalent_and_raw_hash_is_unchanged(self):
        raw_audit = score_benchmark.audit_raw_outputs(RAW)
        raw_hash = raw_audit["aggregate_sha256"]
        c14_old = raw_audit["cases"]["C14"]["variants"]["old"]
        raw_bundle = (
            "# TITLE\n"
            f"{c14_old['title']}\n\n"
            "# BODY\n"
            f"{c14_old['body']}\n"
            "\n# RESPONSE METADATA\n"
            f"{c14_old['metadata']}\n"
        )
        rendered = score_benchmark.render_blind_bundle(c14_old)

        self.assertEqual(
            rendered,
            raw_bundle.replace("old-context.json", "context.json"),
        )
        self.assertIn("<code>context.json</code>", rendered)
        self.assertNotIn("old-context.json", rendered)
        self.assertEqual(score_benchmark.blind_bundle_leak_findings(rendered), [])
        self.assertEqual(
            score_benchmark.tree_digest(RAW)["sha256"],
            raw_hash,
        )

    def test_generate_blind_outputs_succeeds_for_all_14_cases_without_raw_changes(self):
        raw_audit = score_benchmark.audit_raw_outputs(RAW)
        raw_hash = raw_audit["aggregate_sha256"]
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            blind_root = temp_root / "blind"
            blind_map_path = temp_root / "blind_map.json"
            packet_dir = temp_root / "packets"

            result = score_benchmark.generate_blind_outputs(
                raw_audit,
                blind_root=blind_root,
                blind_map_path=blind_map_path,
                packet_dir=packet_dir,
            )

            self.assertTrue(result["blind_audit"]["pass"])
            self.assertEqual(result["blind_audit"]["bundle_count"], 28)
            self.assertTrue(result["packet_audit"]["pass"])
            self.assertEqual(result["packet_audit"]["packet_count"], 14)
            self.assertEqual(len(list(blind_root.rglob("*.md"))), 28)
            self.assertEqual(len(list(packet_dir.glob("*.md"))), 14)
            self.assertTrue(score_benchmark.check_blind(blind_root)["pass"])
            self.assertTrue(score_benchmark.check_packets(packet_dir)["pass"])
            self.assertEqual(score_benchmark.tree_digest(RAW)["sha256"], raw_hash)

    def test_check_blind_reports_bundle_leaks(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            blind_root = Path(temp_dir)
            for case_id in EXPECTED_CASE_IDS:
                case_dir = blind_root / case_id
                case_dir.mkdir(parents=True, exist_ok=True)
                write(case_dir / "X.md", "# TITLE\nClean X\n\n# BODY\nClean body\n")
                write(case_dir / "Y.md", "# TITLE\nClean Y\n\n# BODY\nClean body\n")
            write(
                blind_root / "C14" / "Y.md",
                "# TITLE\nLeak\n\n# BODY\nMachine-readable context old-context.json\n",
            )

            audit = score_benchmark.check_blind(blind_root)

            self.assertFalse(audit["pass"])
            self.assertEqual(audit["bundle_count"], len(EXPECTED_CASE_IDS) * 2)
            self.assertIn(
                {
                    "file": "C14/Y.md",
                    "scope": "candidate_content",
                    "issue": "old/new mapping syntax",
                    "match": "old-context.json",
                },
                audit["issues"],
            )


class ScorerPacketTests(unittest.TestCase):
    def test_packet_leak_check_distinguishes_candidate_text_from_structural_leaks(self):
        clean_packet = score_benchmark.build_scorer_packet_text(
            case=load_case("C01"),
            blinded_candidates={
                "X": {
                    "title": "Keeping old behavior words out of scope",
                    "body": "Review `pr-readability-skill/tests/test_parser.py` first.",
                    "metadata": "",
                },
                "Y": {
                    "title": "New parser guard",
                    "body": "This body mentions the new parser path in ordinary prose.",
                    "metadata": "",
                },
            },
        )
        self.assertEqual(score_benchmark.packet_leak_findings(clean_packet), [])

        candidate_leak = clean_packet.replace(
            "Review `pr-readability-skill/tests/test_parser.py` first.",
            "Review `pr-readability-skill/evals/results/raw/C01/old.md` first.",
        )
        findings = score_benchmark.packet_leak_findings(candidate_leak)
        self.assertEqual(findings[0]["scope"], "candidate_content")

        structural_leak = clean_packet + "\nSeed: task-5-seed\nAssignment: X -> old\n"
        findings = score_benchmark.packet_leak_findings(structural_leak)
        scopes = {finding["scope"] for finding in findings}
        self.assertIn("structure_or_provenance", scopes)

    def test_packet_audit_rejects_exact_identifiers_not_ordinary_old_new_prose(self):
        ordinary = score_benchmark.build_scorer_packet_text(
            case=load_case("C01"),
            blinded_candidates={
                "X": {
                    "title": "Preserve old behavior",
                    "body": "The old behavior remains while the new parser is reviewed.",
                    "metadata": "",
                },
                "Y": {
                    "title": "Review new behavior",
                    "body": "Compare old and new substantive claims.",
                    "metadata": "",
                },
            },
        )
        self.assertEqual(score_benchmark.packet_leak_findings(ordinary), [])

        identifiers = (
            "old-context.json\n"
            "new-context.json\n"
            "pr-readability-skill/evals/results/raw/C01/old.md\n"
            "/raw/C01/new-metadata.md\n"
            "legacy/v1\n"
            "skill: humanize-issue\n"
            "prompt=humanize-pr\n"
            "variant: old\n"
            "variant=new\n"
        )
        findings = score_benchmark.packet_leak_findings(ordinary + identifiers)
        matches = {finding["match"] for finding in findings}
        self.assertTrue(
            {
                "old-context.json",
                "new-context.json",
                "pr-readability-skill/evals/results/raw/C01/old.md",
                "/raw/C01/new-metadata.md",
                "legacy/v1",
                "skill: humanize-issue",
                "prompt=humanize-pr",
                "variant: old",
                "variant=new",
            }.issubset(matches)
        )

    def test_scorer_packet_omits_variant_provenance_and_includes_blank_form(self):
        packet = score_benchmark.build_scorer_packet_text(
            case=load_case("C13"),
            blinded_candidates={
                "X": {
                    "title": "Candidate X",
                    "body": "Body X",
                    "metadata": "meta X",
                },
                "Y": {
                    "title": "Candidate Y",
                    "body": "Body Y",
                    "metadata": "meta Y",
                },
            },
        )
        self.assertIn("# Candidate X", packet)
        self.assertIn("# Candidate Y", packet)
        self.assertIn("# Blank scoring form", packet)
        self.assertNotIn("humanize-issue", packet)
        self.assertNotIn("humanize-pr", packet)
        self.assertNotIn("legacy/v1", packet)
        self.assertEqual(score_benchmark.packet_leak_findings(packet), [])


class ScoresPayloadTests(unittest.TestCase):
    def test_mechanical_scores_reject_forbidden_judgment_fields(self):
        payload = {"cases": [{"case_id": "C01", "pairwise_result": "new"}]}
        with self.assertRaisesRegex(ValueError, "forbidden mechanical score field"):
            score_benchmark.ensure_mechanical_scores_only(payload)


class PrepareFlowTests(unittest.TestCase):
    def test_prepare_writes_scores_but_blocks_blind_generation_when_required_raw_fails(self):
        raw_audit = {
            "pass": False,
            "errors": ["C04: missing body: old.md"],
            "case_ids": list(EXPECTED_CASE_IDS),
            "cases": {},
            "file_count": 98,
            "old_context_count": 14,
            "new_context_count": 0,
            "aggregate_algorithm": "sha256",
            "aggregate_sha256": "deadbeef",
        }
        scores_payload = {"raw_audit": {"pass": False}}
        with mock.patch.object(score_benchmark, "validate_benchmark", return_value=[]), mock.patch.object(
            score_benchmark,
            "audit_raw_outputs",
            return_value=raw_audit,
        ), mock.patch.object(
            score_benchmark,
            "build_scores_payload",
            return_value=scores_payload,
        ), mock.patch.object(score_benchmark, "write_json") as write_json, mock.patch.object(
            score_benchmark,
            "generate_blind_outputs",
        ) as generate_blind_outputs:
            with self.assertRaisesRegex(
                ValueError,
                "raw audit failed: C04: missing body: old.md",
            ):
                score_benchmark.prepare()

        write_json.assert_called_once_with(score_benchmark.SCORES, scores_payload)
        generate_blind_outputs.assert_not_called()

    def test_main_returns_nonzero_when_prepare_is_blocked(self):
        stderr = io.StringIO()
        with mock.patch.object(
            score_benchmark,
            "prepare",
            side_effect=ValueError("raw audit failed: C04: missing body: old.md"),
        ), mock.patch("sys.stderr", stderr):
            result = score_benchmark.main(["prepare"])

        self.assertEqual(result, 1)
        self.assertEqual(
            stderr.getvalue().strip(),
            "PREPARE BLOCKED: raw audit failed: C04: missing body: old.md",
        )


if __name__ == "__main__":
    unittest.main()
