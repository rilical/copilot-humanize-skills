from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.validate_draft import Policy, load_policy, validate_bytes, validate_context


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


class PolicyApiTests(ValidatorTestCase):
    def test_load_policy_returns_immutable_typed_policy(self):
        policy = load_policy(str(self.policy))
        self.assertEqual(policy.policy_version, 1)
        self.assertEqual(policy.identifier_labels[0], "account_id")
        self.assertIsInstance(policy.identifier_labels, tuple)


if __name__ == "__main__":
    unittest.main()
