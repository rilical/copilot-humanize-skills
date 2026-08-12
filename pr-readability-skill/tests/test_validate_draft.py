from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.validate_draft import (
    EXHIBIT_BLOCK_CATEGORIES,
    Policy,
    load_policy,
    validate_bytes,
    validate_context,
)

from tests.fixtures import add_runtime_to_syspath

add_runtime_to_syspath()

from humanize_common import exhibits  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_draft.py"

EXAMPLE_POLICY = {
    "policy_version": 1,
    "forbidden_names": [],
    "identifier_labels": [
        "account_id",
        "business_id",
        "customer_id",
        "enterprise_id",
        "org_id",
        "organization_id",
        "tenant_id",
        "user_id",
    ],
    "max_file_bytes": 1048576,
}


def write(path: Path, value: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else value.encode("utf-8"))
    return path


def valid_context(kind: str = "issue") -> dict[str, object]:
    return {
        "schema_version": 1,
        "object_type": kind,
        "profile": "feature",
        "title": "Synthetic title",
        "summary": "Synthetic summary",
        "claims": [{"status": "observed", "statement": "Synthetic behavior"}],
        "sources": [],
        "unknowns": [],
        "privacy_review": {"reviewed": True},
    }


def v2_inventory_data() -> dict[str, object]:
    """Raw candidate inventory: one attested image, one unattested, one excerpt."""
    return {
        "images": [
            {
                "inventory_id": "INV-IMG-1",
                "origin": "supplied",
                "reference": "https://github.example/assets/membership-composite",
                "content_sha256": None,
                "source_id": "S001",
                "locator": "https://github.example/assets/membership-composite",
                "claim_ids": ["C001"],
                "provenance": "Datadog; supplied query and time window",
                "privacy_attestation": {
                    "inventory_id": "INV-IMG-1",
                    "state": "safe",
                    "authority": "human",
                    "reference": "review note in the incident channel",
                    "reviewed_at": "2026-08-12T00:00:00Z",
                },
                "availability": "available",
                "materiality": "material",
            },
            {
                "inventory_id": "INV-IMG-2",
                "origin": "supplied",
                "reference": "https://github.example/assets/console-view",
                "content_sha256": None,
                "source_id": "S001",
                "locator": "https://github.example/assets/console-view",
                "claim_ids": ["C001"],
                "provenance": "supplied by the reporter",
                "privacy_attestation": None,
                "availability": "available",
                "materiality": "material",
            },
        ],
        "code_excerpts": [
            {
                "inventory_id": "INV-CODE-1",
                "origin": "acquired",
                "source_id": "S002",
                "locator": "example/repository/search_index.rb:20-25",
                "head_sha": "deadbeef",
                "language": "ruby",
                "excerpt": "members.each { |member| root.add(member) }",
                "claim_ids": ["C001"],
                "availability": "available",
                "materiality": "material",
                "content_sha256": None,
                "excerpt_sha256": hashlib.sha256(
                    b"members.each { |member| root.add(member) }"
                ).hexdigest(),
                "excerpt_scan_codes": [],
            }
        ],
    }


def v2_typed_inventory(data: dict[str, object]):
    def image(item: dict[str, object]):
        payload = dict(item)
        payload["claim_ids"] = tuple(payload["claim_ids"])
        attestation = payload.get("privacy_attestation")
        payload["privacy_attestation"] = (
            exhibits.ImagePrivacyAttestation(**attestation) if attestation else None
        )
        return exhibits.RawImageEvidence(**payload)

    def code(item: dict[str, object]):
        payload = dict(item)
        payload["claim_ids"] = tuple(payload["claim_ids"])
        return exhibits.RawCodeEvidence(**payload)

    return exhibits.inventory_from_raw(
        images=tuple(image(item) for item in data["images"]),
        code_excerpts=tuple(code(item) for item in data["code_excerpts"]),
    )


def valid_dossier() -> str:
    """A dossier that satisfies every structural requirement of check #13."""
    return (
        "## Decision summary\n\n"
        "Synthetic summary.\n\n"
        "## Evidence ledger\n\n"
        "### Focused source excerpts\n\n"
        "```ruby\n"
        "## a Ruby comment that is not a dossier heading\n"
        "index.add(root, member)\n"
        "```\n\n"
        "## Conflicts and unknowns\n\n"
        "## Review map\n"
    )


def v2_context(kind: str = "issue") -> dict[str, object]:
    inventory_data = v2_inventory_data()
    inventory = v2_typed_inventory(inventory_data)
    candidates = (
        exhibits.ImageCandidate.from_raw(
            inventory.images[0],
            candidate_id="CIMG001",
            alt_text="Graph of search index membership over the observed window",
            caption="Observed membership composite",
        ),
        exhibits.ImageCandidate.from_raw(
            inventory.images[1],
            candidate_id="CIMG002",
            alt_text="Console view supplied by the reporter",
            caption="Reported console view",
        ),
        exhibits.CodeExcerptCandidate.from_raw(
            inventory.code_excerpts[0],
            candidate_id="CCODE001",
            explanation="The caller adds each root and its members",
        ),
    )
    data = valid_context(kind)
    data["schema_version"] = 2
    data["claims"] = [
        {"claim_id": "C001", "status": "observed", "statement": "Synthetic behavior"}
    ]
    data["sources"] = [
        {"source_id": "S001", "reference": "https://github.example/incident"},
        {"source_id": "S002", "reference": "https://github.example/repository"},
    ]
    data["evidence_inventory"] = inventory_data
    data["evidence_exhibits"] = json.loads(
        json.dumps(exhibits.selection_to_dict(exhibits.select_exhibits(candidates)))
    )
    return data


class ValidatorTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.work = Path(self.temp_dir.name)
        self.title = write(self.work / "title.md", "Synthetic title")
        self.body = write(self.work / "body.md", "Synthetic body")
        self.policy = write(
            self.work / "policy.json",
            json.dumps(EXAMPLE_POLICY),
        )

    def run_cli(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def validate(
        self,
        path: Path | None = None,
        *,
        title: Path | None = None,
        policy: Path | None = None,
        context: Path | None = None,
        dossier: Path | None = None,
        kind: str = "issue",
    ) -> subprocess.CompletedProcess[str]:
        args: list[object] = [
            "--kind",
            kind,
            "--title-file",
            title or self.title,
            "--body",
            path or self.body,
            "--policy",
            policy or self.policy,
        ]
        if context is not None:
            args.extend(["--context", context])
        if dossier is not None:
            args.extend(["--dossier", dossier])
        return self.run_cli(*args)

    def report(self, result: subprocess.CompletedProcess[str]) -> dict[str, object]:
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def assert_blocked_without_echo(
        self,
        value: str,
        category: str,
        *,
        text: str | None = None,
    ) -> dict[str, object]:
        write(self.body, text if text is not None else value)
        result = self.validate()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertNotIn(value, result.stdout)
        self.assertNotIn(value, result.stderr)
        report = self.report(result)
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn(category, {item["category"] for item in report["findings"]})
        return report


class FileSafetyAndReportingTests(ValidatorTestCase):
    def test_missing_policy_fails_closed(self):
        result = self.run_cli(
            "--kind",
            "issue",
            "--title-file",
            self.title,
            "--body",
            self.body,
            "--policy",
            self.work / "missing.json",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn('"status": "ERROR"', result.stdout)

    def test_diagnostic_does_not_echo_value(self):
        value = "4471002"
        report = self.assert_blocked_without_echo(
            value,
            "structured_identifier",
            text=f"account_id: {value}",
        )
        finding = report["findings"][0]
        self.assertEqual(set(finding), {"category", "file", "line"})
        self.assertEqual(finding["file"], "body")
        self.assertEqual(finding["line"], 1)

    def test_missing_input_file_fails_closed(self):
        result = self.validate(self.work / "missing-body.md")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_directory_input_fails_closed(self):
        result = self.validate(self.work)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_invalid_utf8_fails_closed(self):
        write(self.body, b"\xff\xfe")
        result = self.validate()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_oversized_input_fails_closed(self):
        policy = dict(EXAMPLE_POLICY)
        policy["max_file_bytes"] = 16
        write(self.policy, json.dumps(policy))
        write(self.body, "x" * 17)
        result = self.validate()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks are unavailable")
    def test_symlink_input_fails_closed(self):
        target = write(self.work / "target.md", "Synthetic body")
        link = self.work / "body-link.md"
        link.symlink_to(target)
        result = self.validate(link)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_duplicate_policy_key_fails_closed(self):
        write(
            self.policy,
            '{"policy_version":1,"policy_version":1,"forbidden_names":[],'
            '"identifier_labels":["account_id"],"max_file_bytes":1048576}',
        )
        result = self.validate()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_example_policy_has_exact_required_values(self):
        policy_path = ROOT / "policy" / "policy.example.json"
        self.assertEqual(json.loads(policy_path.read_text(encoding="utf-8")), EXAMPLE_POLICY)

    def test_clean_draft_passes_with_minimal_report(self):
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result), {"status": "PASS", "findings": []})


class LayeredDetectorTests(ValidatorTestCase):
    def test_configured_forbidden_name_is_blocked_without_echo(self):
        sensitive = "Example Confidential Organization"
        policy = dict(EXAMPLE_POLICY)
        policy["forbidden_names"] = [sensitive]
        write(self.policy, json.dumps(policy))
        self.assert_blocked_without_echo(
            sensitive,
            "forbidden_name",
            text=f"Impacts {sensitive}.",
        )

    def test_structured_identifier_numeric_uuid_and_opaque_values_are_blocked(self):
        cases = [
            ("numeric", "account_id: 4471002"),
            ("uuid", "tenant_id = 123e4567-e89b-12d3-a456-426614174000"),
            ("opaque", "org_id: org_SYNTHETIC987654"),
        ]
        for name, text in cases:
            with self.subTest(name=name):
                write(self.body, text)
                result = self.validate()
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(self.report(result)["status"], "BLOCK")

    def test_private_key_header_is_blocked(self):
        self.assert_blocked_without_echo(
            "-----BEGIN PRIVATE KEY-----",
            "private_key",
        )

    def test_github_token_prefix_is_blocked(self):
        token = "ghp_" + "A" * 36
        self.assert_blocked_without_echo(token, "github_token")

    def test_authorization_header_is_blocked_for_any_scheme_or_raw_value(self):
        cases = [
            "Bearer SYNTHETIC_CREDENTIAL_123456",
            "Bearer SyntheticBearerToken987654",
            "Basic U3ludGhldGljVXNlcjpQYXNzd29yZA==",
            "Token SYNTHETIC_CREDENTIAL_123456",
            "SYNTHETIC_CREDENTIAL_123456",
            "AbCdEfGhIjKlMnOpQrStUvWx",
        ]
        for value in cases:
            with self.subTest(value=value):
                self.assert_blocked_without_echo(
                    value,
                    "authorization_header",
                    text=f"Authorization: {value}",
                )

    def test_authorization_header_documentation_sentence_passes(self):
        write(self.body, "See the authorization: header docs for details.")
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result), {"status": "PASS", "findings": []})

    def test_sensitive_assignment_is_blocked(self):
        cases = [
            ("password = SyntheticPassword987654", "SyntheticPassword987654"),
            ("token=abc", "abc"),
            ('"api_key": "SyntheticApiKey987654"', "SyntheticApiKey987654"),
        ]
        for text, value in cases:
            with self.subTest(text=text):
                self.assert_blocked_without_echo(
                    value,
                    "sensitive_assignment",
                    text=text,
                )

    def test_url_userinfo_is_blocked(self):
        value = "SyntheticUser:SyntheticPassword"
        self.assert_blocked_without_echo(
            value,
            "url_userinfo",
            text=f"https://{value}@example.invalid/resource",
        )

    def test_sensitive_url_query_is_blocked(self):
        value = "SyntheticToken987654"
        self.assert_blocked_without_echo(
            value,
            "sensitive_query_parameter",
            text=f"[trace](https://example.invalid/run?api_key={value})",
        )

    def test_normalization_views_detect_common_evasions(self):
        cases = [
            ("html entity", "account&#x5f;id: 4471002"),
            ("percent encoding", "account%5Fid: 4471002"),
            ("fullwidth", "account_id：４４７１００２"),
            ("zero width", "account\u200b_id: 4471002"),
            ("code span", "`account_id`: `4471002`"),
        ]
        for name, text in cases:
            with self.subTest(name=name):
                write(self.body, text)
                result = self.validate()
                self.assertEqual(result.returncode, 1, result.stdout)
                report = self.report(result)
                self.assertEqual(report["status"], "BLOCK")
                self.assertIn(
                    "structured_identifier",
                    {item["category"] for item in report["findings"]},
                )

    def test_common_engineering_values_are_not_identifier_findings(self):
        write(
            self.body,
            "\n".join(
                [
                    "Fixes #4471002.",
                    "Progress is 75%.",
                    "The operation took 1682s.",
                    "Observed at 2026-08-10T13:00:38Z.",
                    "Commit 0123456789abcdef0123456789abcdef01234567.",
                ]
            ),
        )
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result)["status"], "PASS")

    def test_title_is_scanned_when_body_is_clean(self):
        value = "4471002"
        write(self.title, f"account_id: {value}")
        write(self.body, "Synthetic clean body")
        result = self.validate()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(value, result.stdout)
        report = self.report(result)
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn("title", {item["file"] for item in report["findings"]})

    def test_uncertain_high_entropy_value_requires_review(self):
        value = "q7Kp9Zx2Mv8Rt4Wy6Bn3Lc5Hd1Js0FgU"
        write(self.body, f"opaque reference {value}")
        result = self.validate()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(value, result.stdout)
        report = self.report(result)
        self.assertEqual(report["status"], "REVIEW")
        self.assertIn("high_entropy", {item["category"] for item in report["findings"]})

    def test_labeled_proper_name_requires_review(self):
        value = "Synthetic Example Corporation"
        write(self.body, f"customer_name: {value}")
        result = self.validate()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(value, result.stdout)
        report = self.report(result)
        self.assertEqual(report["status"], "REVIEW")
        self.assertIn("proper_name", {item["category"] for item in report["findings"]})

    def test_validate_bytes_reports_category_label_and_line_only(self):
        policy = Policy(
            policy_version=1,
            forbidden_names=(),
            identifier_labels=("account_id",),
            max_file_bytes=1048576,
        )
        findings = validate_bytes(
            "synthetic",
            b"first line\naccount_id: 4471002\n",
            policy,
        )
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "structured_identifier")
        self.assertEqual(findings[0].file, "synthetic")
        self.assertEqual(findings[0].line, 2)
        self.assertNotIn("4471002", repr(findings[0]))


class ContextValidationTests(ValidatorTestCase):
    def write_context(self, data: object | str) -> Path:
        text = data if isinstance(data, str) else json.dumps(data)
        return write(self.work / "context.json", text)

    def test_valid_context_is_validated_and_scanned_in_same_command(self):
        context = self.write_context(valid_context())
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result)["status"], "PASS")

    def test_context_object_type_must_match_kind(self):
        context = self.write_context(valid_context("pr"))
        result = self.validate(context=context, kind="issue")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_duplicate_context_key_fails_closed(self):
        context = self.write_context(
            '{"schema_version":1,"schema_version":1,"object_type":"issue"}'
        )
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_unknown_context_field_fails_closed(self):
        data = valid_context()
        data["unexpected"] = "Synthetic value"
        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_missing_required_context_field_fails_closed(self):
        data = valid_context()
        del data["privacy_review"]
        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.report(result)["status"], "ERROR")

    def test_claim_status_must_use_required_vocabulary(self):
        allowed = [
            "observed",
            "verified",
            "reported",
            "inferred",
            "expected",
            "unknown",
            "refuted",
        ]
        for status in allowed:
            with self.subTest(status=status):
                data = valid_context()
                data["claims"] = [{"status": status}]
                self.assertEqual(validate_context(data, "issue"), [])

        data = valid_context()
        data["claims"] = [{"status": "proven"}]
        findings = validate_context(data, "issue")
        self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_tests_may_be_empty_but_each_supplied_test_needs_command_and_status(self):
        data = valid_context()
        data["tests"] = []
        self.assertEqual(validate_context(data, "issue"), [])

        for incomplete in [{"command": "python3 -m unittest"}, {"status": "passed"}]:
            with self.subTest(incomplete=incomplete):
                data["tests"] = [incomplete]
                findings = validate_context(data, "issue")
                self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_context_depth_list_and_string_limits_fail_closed(self):
        too_deep: object = "leaf"
        for _ in range(14):
            too_deep = [too_deep]

        cases = [
            ("depth", too_deep),
            ("list", ["item"] * 1001),
            ("string", "x" * 100001),
        ]
        for name, value in cases:
            with self.subTest(name=name):
                data = valid_context()
                data["sources"] = value
                findings = validate_context(data, "issue")
                self.assertEqual({item.category for item in findings}, {"context_limits"})

    def test_context_is_scanned_and_diagnostic_does_not_echo_value(self):
        value = "4471002"
        data = valid_context()
        data["summary"] = f"account_id: {value}"
        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(value, result.stdout)
        self.assertNotIn(value, result.stderr)
        report = self.report(result)
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn("context", {item["file"] for item in report["findings"]})

    def test_schema_documents_required_context_contract(self):
        schema_path = ROOT / "schemas" / "context.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["additionalProperties"], False)
        self.assertEqual(
            schema["required"],
            [
                "schema_version",
                "object_type",
                "profile",
                "title",
                "summary",
                "claims",
                "sources",
                "unknowns",
                "privacy_review",
            ],
        )


class ContextVersionTwoTests(ValidatorTestCase):
    """Schema v2 adds an evidence coverage claim that v1 never made.

    A v1 context stays exactly as valid as it was, and stays exactly as
    silent: it says nothing about screenshots or excerpts, so nothing here
    may start blocking it. A v2 context is the opposite — it asserts that
    every candidate the raw inventory produced was either included or
    typed as omitted, and the validator has to be able to prove that
    against the raw inventory before any success status is printed.
    """

    def write_context(self, data: object | str) -> Path:
        text = data if isinstance(data, str) else json.dumps(data)
        return write(self.work / "context.json", text)

    def test_v1_context_is_unchanged_and_makes_no_exhibit_claim(self):
        self.assertEqual(validate_context(valid_context(), "issue"), [])

    def test_v1_context_may_not_carry_evidence_collections(self):
        for key in ("evidence_inventory", "evidence_exhibits"):
            with self.subTest(key=key):
                data = valid_context()
                data[key] = {}
                findings = validate_context(data, "issue")
                self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_v2_context_with_a_reconciled_package_passes(self):
        # The package itself is clean, so the only finding left is the
        # dossier that was never supplied — a review note about a check that
        # did not run, not a defect in the package.
        data = v2_context()
        self.assertEqual(
            {item.category for item in validate_context(data, "issue")},
            {"exhibit_dossier_missing"},
        )

        context = self.write_context(data)
        dossier = write(self.work / "dossier.md", valid_dossier())
        result = self.validate(context=context, dossier=dossier)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result)["status"], "PASS")

    def test_v2_requires_both_evidence_collections(self):
        for key in ("evidence_inventory", "evidence_exhibits"):
            with self.subTest(key=key):
                data = v2_context()
                del data[key]
                findings = validate_context(data, "issue")
                self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_v2_requires_unique_claim_ids(self):
        data = v2_context()
        data["claims"] = [
            {"claim_id": "C001", "status": "observed", "statement": "Synthetic behavior"},
            {"claim_id": "C001", "status": "reported", "statement": "Synthetic report"},
        ]
        findings = validate_context(data, "issue")
        self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_v2_requires_unique_source_ids(self):
        data = v2_context()
        data["sources"] = [{"source_id": "S001"}, {"source_id": "S001"}]
        findings = validate_context(data, "issue")
        self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_v2_claims_and_sources_need_identifiers(self):
        data = v2_context()
        data["claims"] = [{"status": "observed"}]
        findings = validate_context(data, "issue")
        self.assertEqual({item.category for item in findings}, {"context_schema"})

        data = v2_context()
        data["sources"] = [{"reference": "https://github.example/run"}]
        findings = validate_context(data, "issue")
        self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_silently_dropped_candidate_blocks_the_package(self):
        data = v2_context()
        exhibits_data = data["evidence_exhibits"]
        exhibits_data["omissions"] = [
            omission
            for omission in exhibits_data["omissions"]
            if omission["candidate_id"] != "CIMG002"
        ]
        findings = validate_context(data, "issue")
        categories = {item.category for item in findings}
        self.assertIn("exhibit_candidate_coverage", categories)
        # The dossier note rides along because no dossier is supplied here;
        # what matters is that every *package* finding is a blocking one.
        self.assertTrue(
            categories - {"exhibit_dossier_missing"} <= EXHIBIT_BLOCK_CATEGORIES,
            categories,
        )

        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 1)
        report = self.report(result)
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn("exhibit_candidate_coverage", {item["category"] for item in report["findings"]})

    def test_package_that_contradicts_the_raw_inventory_blocks(self):
        data = v2_context()
        data["evidence_exhibits"]["candidates"][0]["locator"] = "https://github.example/other"
        findings = validate_context(data, "issue")
        self.assertTrue(findings)
        self.assertTrue(
            all(item.category.startswith("exhibit_") for item in findings),
            [item.category for item in findings],
        )

        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.report(result)["status"], "BLOCK")

    def test_exhibit_findings_never_echo_supplied_values(self):
        secret = "4471002"
        data = v2_context()
        data["evidence_exhibits"]["images"][0]["reference"] = (
            "https://github.example/assets/account_id-{0}".format(secret)
        )
        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertIn(result.returncode, (1, 2))
        self.assertNotIn(secret, result.stdout)
        self.assertNotIn(secret, result.stderr)

    def test_malformed_evidence_collections_fail_closed_as_errors(self):
        for mutation in (
            lambda data: data.__setitem__("evidence_inventory", []),
            lambda data: data.__setitem__("evidence_exhibits", "none"),
            lambda data: data["evidence_exhibits"].__setitem__("unexpected", 1),
        ):
            with self.subTest(mutation=mutation):
                data = v2_context()
                mutation(data)
                findings = validate_context(data, "issue")
                self.assertEqual({item.category for item in findings}, {"context_schema"})

    def test_missing_runtime_fails_closed_rather_than_passing(self):
        module = sys.modules["scripts.validate_draft"]
        original = module.load_exhibit_validation

        def unavailable():
            raise ImportError("runtime unavailable")

        module.load_exhibit_validation = unavailable
        self.addCleanup(setattr, module, "load_exhibit_validation", original)

        findings = validate_context(v2_context(), "issue")
        self.assertEqual({item.category for item in findings}, {"context_runtime"})

    def test_schema_documents_the_version_two_evidence_contract(self):
        schema_path = ROOT / "schemas" / "context.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema_version"]["enum"], [1, 2])
        for key in ("evidence_inventory", "evidence_exhibits"):
            self.assertIn(key, schema["properties"])
            self.assertIs(schema["properties"][key]["additionalProperties"], False)
        exhibits_schema = schema["properties"]["evidence_exhibits"]
        self.assertEqual(
            sorted(exhibits_schema["required"]),
            ["candidates", "code_excerpts", "delivery_status", "images", "omissions"],
        )
        branches = json.dumps(schema["allOf"])
        self.assertIn("evidence_inventory", branches)
        self.assertIn("evidence_exhibits", branches)


class PolicyApiTests(ValidatorTestCase):
    def test_load_policy_returns_immutable_typed_policy(self):
        policy = load_policy(str(self.policy))
        self.assertEqual(policy.policy_version, 1)
        self.assertEqual(policy.identifier_labels[0], "account_id")
        self.assertIsInstance(policy.identifier_labels, tuple)


class AwsAccessKeyDetectorTests(ValidatorTestCase):
    """The runtime scanner blocks AWS access keys; the final validator did not.

    Defense in depth means the last gate does not have a hole the first gate
    covers. A key that reached a draft body by any path other than the
    exhibit pipeline was previously only caught by the generic entropy
    heuristic, which is a REVIEW, not a BLOCK.
    """

    _AWS_KEY = "AKIA" + ("Q7" * 8)

    def test_aws_access_key_in_the_body_blocks_without_echoing_it(self):
        report = self.assert_blocked_without_echo(
            self._AWS_KEY,
            "aws_access_key",
            text="AWS_ACCESS_KEY_ID={0}\n".format(self._AWS_KEY),
        )
        self.assertEqual(report["status"], "BLOCK")

    def test_aws_access_key_category_is_a_block_category(self):
        from scripts.validate_draft import BLOCK_CATEGORIES

        self.assertIn("aws_access_key", BLOCK_CATEGORIES)


class DossierGateTests(ValidatorTestCase):
    """Check #13 only runs when the rendered dossier is actually handed to it.

    `validate_exhibit_context` takes `dossier` as a keyword-only argument
    that defaults to `None`, and the production CLI never passed one — so
    the dossier structure check existed, was tested in isolation, and never
    ran against a real draft.
    """

    def write_context(self, data: object) -> Path:
        return write(self.work / "context.json", json.dumps(data))

    def valid_dossier(self) -> str:
        return valid_dossier()

    def test_valid_dossier_passes_the_structure_gate(self):
        context = self.write_context(v2_context())
        dossier = write(self.work / "dossier.md", self.valid_dossier())
        result = self.validate(context=context, dossier=dossier)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.report(result)["status"], "PASS")

    def test_malformed_dossier_blocks_through_the_cli(self):
        context = self.write_context(v2_context())
        dossier = write(
            self.work / "dossier.md",
            "## Decision summary\n\n## Evidence ledger\n\n## Review map\n",
        )
        result = self.validate(context=context, dossier=dossier)
        self.assertEqual(result.returncode, 1, result.stdout)
        report = self.report(result)
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn(
            "exhibit_dossier_structure", {item["category"] for item in report["findings"]}
        )

    def test_promoted_exhibit_subsection_blocks_through_the_cli(self):
        context = self.write_context(v2_context())
        dossier = write(
            self.work / "dossier.md",
            "## Decision summary\n\n## Evidence ledger\n\n## Evidence media\n\n"
            "## Conflicts and unknowns\n\n## Review map\n",
        )
        result = self.validate(context=context, dossier=dossier)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(
            "exhibit_dossier_structure",
            {item["category"] for item in self.report(result)["findings"]},
        )

    def test_a_missing_dossier_is_reported_rather_than_passed_over(self):
        # Silence is the failure mode this whole gate was written to avoid.
        # Validating an exhibit package without the dossier skips check #13
        # entirely, and reporting PASS makes an unrun check look like a
        # passed one. It is a review finding, not a block: the dossier may
        # legitimately not exist yet.
        context = self.write_context(v2_context())
        result = self.validate(context=context)
        report = self.report(result)
        self.assertEqual(report["status"], "REVIEW")
        self.assertIn(
            "exhibit_dossier_missing", {item["category"] for item in report["findings"]}
        )

    def test_supplying_the_dossier_clears_the_missing_finding(self):
        context = self.write_context(v2_context())
        dossier = write(self.work / "dossier.md", self.valid_dossier())
        report = self.report(self.validate(context=context, dossier=dossier))
        self.assertNotIn(
            "exhibit_dossier_missing", {item["category"] for item in report["findings"]}
        )

    def test_a_v1_context_is_not_asked_for_a_dossier(self):
        # v1 has no exhibit package, so there is nothing for a dossier to
        # carry and nothing was skipped.
        context = self.write_context(valid_context())
        report = self.report(self.validate(context=context))
        self.assertEqual(report["status"], "PASS")
        self.assertNotIn(
            "exhibit_dossier_missing", {item["category"] for item in report["findings"]}
        )


class DossierFlagDocumentationTests(unittest.TestCase):
    """A flag the published instructions never mention will never be used.

    `--dossier` is what makes the dossier structure check run at all. It
    existed in the parser while both skills documented a command line
    without it, which is why the gate never ran in production.
    """

    SKILLS_ROOT = Path(__file__).resolve().parents[2] / ".github" / "skills"

    def skill_text(self, name: str) -> str:
        return (self.SKILLS_ROOT / name / "SKILL.md").read_text(encoding="utf-8")

    def test_both_skills_document_the_dossier_flag(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                self.assertIn("--dossier", self.skill_text(name))

    def test_the_flag_is_documented_on_the_validator_command(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                text = self.skill_text(name)
                block = text[text.index("validate_draft.py") :]
                block = block[: block.index("```")]
                self.assertIn("--dossier", block)


class ExhibitFindingDetailTests(ValidatorTestCase):
    """A finding that cannot identify its exhibit cannot be acted on.

    Every exhibit finding collapsed to `{"category": ..., "file": "context"}`,
    discarding the safe, scan-checked subject the runtime had already
    computed. The identifier is what turns "something is wrong in your
    context" into "exhibit EIMG002 is wrong".
    """

    def write_context(self, data: object) -> Path:
        return write(self.work / "context.json", json.dumps(data))

    def failing_context(self) -> dict[str, object]:
        data = v2_context()
        exhibits_data = data["evidence_exhibits"]
        exhibits_data["omissions"] = [
            omission
            for omission in exhibits_data["omissions"]
            if omission["candidate_id"] != "CIMG002"
        ]
        return data

    def test_exhibit_finding_names_the_failing_subject(self):
        context = self.write_context(self.failing_context())
        result = self.validate(context=context)
        self.assertEqual(result.returncode, 1, result.stdout)
        findings = self.report(result)["findings"]
        coverage = [
            item
            for item in findings
            if item["category"] == "exhibit_candidate_coverage"
        ]
        self.assertTrue(coverage, findings)
        self.assertEqual(coverage[0]["subject"], "CIMG002")
        self.assertTrue(coverage[0]["detail"])

    def test_a_finding_without_a_subject_omits_the_key_entirely(self):
        """A value-free finding stays value-free.

        The report's base shape is a fixed `{category, file, line}` triple, and
        a sibling test asserts that exact key set to keep the diagnostic from
        becoming a leak channel. `subject`/`detail` are additive and only
        appear where the runtime actually identified something, so a
        non-exhibit finding is byte-for-byte what it always was.
        """

        write(self.body, "account_id: 4471002\n")
        result = self.validate()
        self.assertEqual(result.returncode, 1, result.stdout)
        findings = self.report(result)["findings"]
        self.assertTrue(findings)
        for item in findings:
            self.assertEqual(set(item), {"category", "file", "line"})

    def test_finding_subject_never_carries_a_supplied_value(self):
        secret = "ghp_" + ("e" * 36)
        data = v2_context()
        data["evidence_exhibits"]["images"][0]["exhibit_id"] = secret
        context = self.write_context(data)
        result = self.validate(context=context)
        self.assertIn(result.returncode, (1, 2))
        self.assertNotIn(secret, result.stdout)
        self.assertNotIn(secret, result.stderr)


if __name__ == "__main__":
    unittest.main()
