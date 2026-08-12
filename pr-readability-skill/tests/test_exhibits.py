"""Tests for typed evidence exhibit candidates, dedup, selection, and reconciliation."""

from __future__ import annotations

import unittest

from tests.fixtures import add_runtime_to_syspath

add_runtime_to_syspath()

from humanize_common import exhibits  # noqa: E402
from humanize_common import humanize_runtime  # noqa: E402


# --- Fixture helpers -------------------------------------------------------
#
# These build ready-to-select typed candidates (`safe_image`/`safe_code`) and
# raw mechanical inventory items (`image`/`code`/`raw_inventory`) directly,
# the same way an upstream acquisition/rendering stage would, without
# depending on any module outside `humanize_common.exhibits`.


def attestation(inventory_id, *, state="safe", authority="human"):
    return exhibits.ImagePrivacyAttestation(
        inventory_id=inventory_id,
        state=state,
        authority=authority,
        reference="attestation-{0}".format(inventory_id),
        reviewed_at="2026-08-12T00:00:00Z",
    )


def safe_image(
    candidate_id="IMG001",
    *,
    inventory_id=None,
    privacy_state="safe",
    reference="https://github.example/assets/asset-1",
    content_sha256=None,
    materiality="material",
    availability="available",
    attestation_authority="human",
    claim_ids=("C001",),
):
    inventory_id = inventory_id or candidate_id
    privacy_attestation = None
    if privacy_state == "safe" and attestation_authority is not None:
        privacy_attestation = attestation(inventory_id, authority=attestation_authority)
    locator = reference if reference is not None else "local-only:{0}".format(candidate_id)
    return exhibits.ImageCandidate(
        inventory_id=inventory_id,
        candidate_id=candidate_id,
        source_id="S001",
        origin="supplied",
        reference=reference,
        locator=locator,
        normalized_locator=exhibits.normalize_locator("image", locator, reference=reference),
        content_sha256=content_sha256,
        claim_ids=claim_ids,
        materiality=materiality,
        privacy_state=privacy_state,
        availability=availability,
        alt_text="Datadog graph showing membership rising during the observed window",
        caption="Supports the observed membership growth claim",
        provenance="Datadog; supplied query and time window",
        limitations=("shows temporal correlation only",),
        privacy_attestation=privacy_attestation,
        scan_codes=(),
    )


def safe_code(
    candidate_id="CODE001",
    *,
    inventory_id=None,
    materiality="material",
    availability="available",
    privacy_state="safe",
    excerpt="members.each { |member| root.add(member) }",
    scan_codes=(),
    claim_ids=("C001",),
):
    inventory_id = inventory_id or candidate_id
    locator = "example/repository/search_index.rb:20-25"
    return exhibits.CodeExcerptCandidate(
        inventory_id=inventory_id,
        candidate_id=candidate_id,
        source_id="S002",
        origin="acquired",
        locator=locator,
        normalized_locator=exhibits.normalize_locator(
            "code_excerpt", locator, head_sha="deadbeef"
        ),
        content_sha256=None,
        claim_ids=claim_ids,
        materiality=materiality,
        privacy_state=privacy_state,
        availability=availability,
        language="ruby",
        excerpt=excerpt,
        head_sha="deadbeef",
        explanation="The caller adds each root and its members",
        limitations=("does not establish production frequency",),
        scan_codes=scan_codes,
    )


def image(inventory_id, **overrides):
    fields = dict(
        inventory_id=inventory_id,
        origin="supplied",
        reference="https://github.example/assets/{0}".format(inventory_id),
        content_sha256=None,
        source_id="S001",
        locator="https://github.example/assets/{0}".format(inventory_id),
        claim_ids=("C001",),
        provenance="Datadog dashboard",
        privacy_attestation=attestation(inventory_id),
        availability="available",
        materiality="material",
    )
    fields.update(overrides)
    return exhibits.RawImageEvidence(**fields)


def code(inventory_id, **overrides):
    fields = dict(
        inventory_id=inventory_id,
        origin="acquired",
        source_id="S002",
        locator="example/repository/search_index.rb:20-25",
        head_sha="deadbeef",
        language="ruby",
        excerpt="members.each { |member| root.add(member) }",
        claim_ids=("C001",),
        availability="available",
        materiality="material",
    )
    fields.update(overrides)
    return exhibits.RawCodeEvidence(**fields)


def raw_inventory(*items):
    images = tuple(item for item in items if isinstance(item, exhibits.RawImageEvidence))
    code_excerpts = tuple(item for item in items if isinstance(item, exhibits.RawCodeEvidence))
    return exhibits.inventory_from_raw(images=images, code_excerpts=code_excerpts)


class SelectionTests(unittest.TestCase):
    def test_material_safe_image_and_code_become_exhibits(self):
        selection = exhibits.select_exhibits((safe_image(), safe_code()))
        self.assertEqual(len(selection.images), 1)
        self.assertEqual(len(selection.code_excerpts), 1)
        self.assertEqual(selection.delivery_status, "complete")
        self.assertEqual(selection.omissions, ())

    def test_privacy_unknown_image_is_omitted(self):
        selection = exhibits.select_exhibits((safe_image(privacy_state="unknown"),))
        self.assertEqual(selection.images, ())
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")
        self.assertEqual(selection.delivery_status, "degraded")

    def test_privacy_blocked_image_is_omitted(self):
        selection = exhibits.select_exhibits((safe_image(privacy_state="blocked"),))
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

    def test_model_only_attestation_is_not_sufficient(self):
        # A "safe" state with no matching human/host attestation must still block:
        # a model cannot promote its own judgment to a privacy attestation.
        selection = exhibits.select_exhibits(
            (safe_image(privacy_state="safe", attestation_authority=None),)
        )
        self.assertEqual(selection.images, ())
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

    def test_mismatched_attestation_inventory_id_is_not_sufficient(self):
        candidate = safe_image()
        mismatched = candidate.__class__(
            **{**candidate.__dict__, "privacy_attestation": attestation("SOME-OTHER-ID")}
        )
        selection = exhibits.select_exhibits((mismatched,))
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

    def test_local_image_without_host_reference_degrades(self):
        selection = exhibits.select_exhibits((safe_image(reference=None),))
        self.assertEqual(selection.omissions[0].reason, "unsupported_host_reference")
        self.assertEqual(selection.delivery_status, "degraded")

    def test_unavailable_image_content_is_omitted(self):
        selection = exhibits.select_exhibits((safe_image(availability="unavailable"),))
        self.assertEqual(selection.omissions[0].reason, "unavailable_content")

    def test_limited_acquisition_image_is_omitted(self):
        selection = exhibits.select_exhibits((safe_image(availability="limited"),))
        self.assertEqual(selection.omissions[0].reason, "acquisition_limited")

    def test_nonmaterial_image_is_omitted_as_irrelevant(self):
        selection = exhibits.select_exhibits((safe_image(materiality="nonmaterial"),))
        self.assertEqual(selection.omissions[0].reason, "irrelevant")

    def test_undetermined_materiality_image_is_rejected_not_omitted(self):
        # `redundant`/`irrelevant` are valid omission reasons only for
        # `nonmaterial` candidates. `undetermined` is a transitional state:
        # selection must fail closed with a typed error rather than silently
        # discarding potentially material evidence under an "irrelevant" label.
        with self.assertRaises(exhibits.UndeterminedMaterialityError):
            exhibits.select_exhibits((safe_image(materiality="undetermined"),))

    def test_undetermined_materiality_code_is_rejected_not_omitted(self):
        with self.assertRaises(exhibits.UndeterminedMaterialityError):
            exhibits.select_exhibits((safe_code(materiality="undetermined"),))

    def test_high_confidence_secret_blocks_code_excerpt(self):
        excerpt = 'token = "ghp_' + ("a" * 36) + '"'
        _, codes = humanize_runtime.scan_code_excerpt(excerpt)
        self.assertIn("protected_value_excluded", codes)
        candidate = safe_code(excerpt=excerpt, privacy_state="blocked", scan_codes=codes)
        selection = exhibits.select_exhibits((candidate,))
        self.assertEqual(selection.code_excerpts, ())
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

    def test_authorization_header_credential_is_fully_matched_not_partially(self):
        # The shared `authorization_header` pattern feeds both
        # `scan_and_redact` (prose bodies) and `scan_code_excerpt` (code
        # exhibits). A regex that matches only the auth scheme token and
        # stops before the credential would let `scan_and_redact` echo the
        # live credential value right next to the
        # "[protected value removed]" marker, and would give a code exhibit
        # a false sense of full coverage from a detector that only looked
        # for *a* match, not for how much of the credential it covers.
        scheme = "Bearer"
        credential = "example-placeholder-credential-" + ("x" * 24)
        excerpt = 'curl -H "Authorization: {0} {1}" https://api.example.com'.format(
            scheme, credential
        )

        _, scan_codes = humanize_runtime.scan_code_excerpt(excerpt)
        self.assertIn("protected_value_excluded", scan_codes)

        cleaned, redact_codes = humanize_runtime.scan_and_redact(excerpt)
        self.assertIn("protected_value_excluded", redact_codes)
        self.assertNotIn(credential, cleaned)

        candidate = safe_code(excerpt=excerpt, privacy_state="blocked", scan_codes=scan_codes)
        selection = exhibits.select_exhibits((candidate,))
        self.assertEqual(selection.code_excerpts, ())
        self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

    def test_lower_confidence_ruby_assignment_is_reviewed_not_rewritten(self):
        excerpt = "def initialize(token:, secret: nil)\n  @token = token\nend\n"
        cleaned, codes = humanize_runtime.scan_code_excerpt(excerpt)
        self.assertEqual(cleaned, excerpt)
        self.assertIn("sensitive_assignment_review", codes)
        candidate = safe_code(excerpt=excerpt, scan_codes=codes)
        selection = exhibits.select_exhibits((candidate,))
        self.assertEqual(len(selection.code_excerpts), 1)
        self.assertIn("sensitive_assignment_review", selection.code_excerpts[0].review_codes)
        self.assertEqual(selection.code_excerpts[0].excerpt, excerpt)

    def test_exact_duplicates_coalesce_and_keep_alias_coverage(self):
        selection = exhibits.select_exhibits((safe_image("IMG001"), safe_image("IMG002")))
        self.assertEqual(len(selection.candidates), 1)
        self.assertEqual(selection.candidates[0].alias_candidate_ids, ("IMG002",))
        self.assertEqual(len(selection.images), 1)

    def test_exact_duplicates_by_content_hash_coalesce(self):
        first = safe_image("IMG001", reference="https://github.example/assets/a", content_sha256="deadbeef")
        second = safe_image("IMG002", reference="https://github.example/assets/b", content_sha256="deadbeef")
        selection = exhibits.select_exhibits((first, second))
        self.assertEqual(len(selection.candidates), 1)
        self.assertEqual(selection.candidates[0].alias_candidate_ids, ("IMG002",))

    def test_distinct_candidates_supporting_different_claims_remain_separate(self):
        first = safe_image("IMG001", reference="https://github.example/assets/a", claim_ids=("C001",))
        second = safe_image("IMG002", reference="https://github.example/assets/b", claim_ids=("C002",))
        selection = exhibits.select_exhibits((first, second))
        self.assertEqual(len(selection.candidates), 2)
        self.assertEqual(len(selection.images), 2)

    def test_selection_to_dict_is_json_serializable(self):
        import json

        selection = exhibits.select_exhibits((safe_image(), safe_code()))
        payload = exhibits.selection_to_dict(selection)
        serialized = json.dumps(payload)
        self.assertIn("delivery_status", payload)
        self.assertEqual(payload["delivery_status"], "complete")
        self.assertIsInstance(serialized, str)


class ReconciliationTests(unittest.TestCase):
    def test_raw_inventory_item_cannot_disappear_from_prepared_candidates(self):
        inventory = raw_inventory(image("RAWIMG001"), code("RAWCODE001"))
        prepared = exhibits.prepare_candidates(inventory, omit_inventory_ids={"RAWIMG001"})
        findings = exhibits.reconcile_inventory(inventory, prepared)
        self.assertEqual(findings, ("RAWIMG001",))

    def test_fully_prepared_inventory_reconciles_with_no_findings(self):
        inventory = raw_inventory(image("RAWIMG001"), code("RAWCODE001"))
        prepared = exhibits.prepare_candidates(inventory)
        findings = exhibits.reconcile_inventory(inventory, prepared)
        self.assertEqual(findings, ())
        self.assertEqual(len(prepared), 2)

    def test_prepared_candidates_retain_raw_inventory_id_and_provenance(self):
        inventory = raw_inventory(image("RAWIMG001"), code("RAWCODE001"))
        prepared = exhibits.prepare_candidates(inventory)
        by_inventory_id = {candidate.inventory_id: candidate for candidate in prepared}
        self.assertEqual(
            by_inventory_id["RAWIMG001"].locator, "https://github.example/assets/RAWIMG001"
        )
        self.assertEqual(by_inventory_id["RAWIMG001"].origin, "supplied")
        self.assertEqual(
            by_inventory_id["RAWCODE001"].locator, "example/repository/search_index.rb:20-25"
        )
        self.assertEqual(by_inventory_id["RAWCODE001"].origin, "acquired")

    def test_omitting_multiple_raw_items_reports_all_of_them(self):
        inventory = raw_inventory(image("RAWIMG001"), code("RAWCODE001"))
        prepared = exhibits.prepare_candidates(
            inventory, omit_inventory_ids={"RAWIMG001", "RAWCODE001"}
        )
        findings = exhibits.reconcile_inventory(inventory, prepared)
        self.assertEqual(findings, ("RAWIMG001", "RAWCODE001"))

    def test_inventory_from_raw_rejects_duplicate_inventory_ids(self):
        with self.assertRaises(ValueError):
            exhibits.inventory_from_raw(images=(image("DUP"), image("DUP")))

    def test_prepared_image_candidate_scans_textual_fields(self):
        secret_token = "ghp_" + ("a" * 36)
        tainted = image(
            "RAWIMG002",
            provenance="dashboard token {0} was used for the query".format(secret_token),
        )
        inventory = raw_inventory(tainted)
        prepared = exhibits.prepare_candidates(inventory)
        self.assertNotIn(secret_token, prepared[0].provenance)
        self.assertIn("protected_value_excluded", prepared[0].scan_codes)

    def test_prepared_code_candidate_never_rewrites_excerpt_text(self):
        tainted = code(
            "RAWCODE002",
            excerpt='token = "ghp_' + ("b" * 36) + '"',
        )
        inventory = raw_inventory(tainted)
        prepared = exhibits.prepare_candidates(inventory)
        self.assertEqual(prepared[0].excerpt, tainted.excerpt)
        self.assertEqual(prepared[0].privacy_state, "blocked")
        self.assertIn("protected_value_excluded", prepared[0].scan_codes)


class NormalizationTests(unittest.TestCase):
    def test_url_normalization_lowercases_scheme_and_host(self):
        normalized = exhibits.normalize_locator(
            "image", "HTTPS://GitHub.Example/assets/abc?x=1"
        )
        self.assertEqual(normalized, "https://github.example/assets/abc?x=1")

    def test_url_normalization_strips_non_content_fragment(self):
        normalized = exhibits.normalize_locator(
            "image", "https://github.example/assets/abc#ignored"
        )
        self.assertEqual(normalized, "https://github.example/assets/abc")

    def test_url_normalization_keeps_line_anchor_fragment(self):
        normalized = exhibits.normalize_locator(
            "image", "https://github.example/blob/main/a.rb#L10-L20"
        )
        self.assertTrue(normalized.endswith("#L10-L20"))

    def test_code_locator_normalization_includes_head_sha(self):
        normalized = exhibits.normalize_locator(
            "code_excerpt", "example/repository/path.rb:120-128", head_sha="abcdef1"
        )
        self.assertEqual(normalized, "example/repository/path.rb:120-128@abcdef1")

    def test_none_reference_normalizes_to_none(self):
        self.assertIsNone(exhibits.normalize_locator("image", None, reference=None))


if __name__ == "__main__":
    unittest.main()
