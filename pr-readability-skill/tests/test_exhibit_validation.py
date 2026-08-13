"""Tests for deterministic evidence exhibit package validation."""

from __future__ import annotations

import copy
import json
import unittest

from tests.fixtures import REPO_ROOT, add_runtime_to_syspath

add_runtime_to_syspath()

from humanize_common import exhibits  # noqa: E402
from humanize_common import validation  # noqa: E402

from tests.fixtures.search_index_rca import build_search_index_rca  # noqa: E402

DEMO_DIR = REPO_ROOT / "pr-readability-skill" / "demo" / "evidence-exhibits"


# --- Fixture helpers -------------------------------------------------------
#
# One raw inventory drives every package below: a safe attested image, an
# image with no privacy attestation, an image with no resolvable host
# reference, and one acquired Ruby excerpt. The correct package for that
# inventory includes one image and one excerpt and records two typed
# omissions, so every negative case below is a single deliberate mutation of
# a package that is otherwise exactly right.


def attestation(inventory_id, *, state="safe", authority="human"):
    return exhibits.ImagePrivacyAttestation(
        inventory_id=inventory_id,
        state=state,
        authority=authority,
        reference="attestation-{0}".format(inventory_id),
        reviewed_at="2026-08-12T00:00:00Z",
    )


def raw_inventory():
    safe = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-1",
        origin="supplied",
        reference="https://github.example/assets/membership-composite",
        content_sha256=None,
        source_id="S001",
        locator="https://github.example/assets/membership-composite",
        claim_ids=("C001",),
        provenance="Datadog; supplied query and time window",
        privacy_attestation=attestation("INV-IMG-1"),
        availability="available",
        materiality="material",
    )
    unattested = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-2",
        origin="supplied",
        reference="https://github.example/assets/console-view",
        content_sha256=None,
        source_id="S001",
        locator="https://github.example/assets/console-view",
        claim_ids=("C001",),
        provenance="supplied by the reporter",
        privacy_attestation=None,
        availability="available",
        materiality="material",
    )
    hostless = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-3",
        origin="supplied",
        reference=None,
        content_sha256=None,
        source_id="S001",
        locator="local-only:INV-IMG-3",
        claim_ids=("C001",),
        provenance="supplied by the reporter",
        privacy_attestation=attestation("INV-IMG-3"),
        availability="available",
        materiality="material",
    )
    code = exhibits.RawCodeEvidence(
        inventory_id="INV-CODE-1",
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
    return exhibits.inventory_from_raw(
        images=(safe, unattested, hostless), code_excerpts=(code,)
    )


def valid_package():
    inventory = raw_inventory()
    candidates = (
        exhibits.ImageCandidate.from_raw(
            inventory.images[0],
            candidate_id="CIMG001",
            alt_text="Datadog graph of search index membership over the observed window",
            caption="Observed membership composite",
        ),
        exhibits.ImageCandidate.from_raw(
            inventory.images[1],
            candidate_id="CIMG002",
            alt_text="Console view supplied by the reporter",
            caption="Reported console view",
        ),
        exhibits.ImageCandidate.from_raw(
            inventory.images[2],
            candidate_id="CIMG003",
            alt_text="Local capture supplied by the reporter",
            caption="Reported local capture",
        ),
        exhibits.CodeExcerptCandidate.from_raw(
            inventory.code_excerpts[0],
            candidate_id="CCODE001",
            explanation="The caller adds each root and its members",
        ),
    )
    return exhibits.selection_to_dict(exhibits.select_exhibits(candidates))


def mutate(**changes):
    data = valid_package()
    for key, change in changes.items():
        change(data[key])
    return data


def silent_omission():
    """The hostless image is neither included nor recorded as omitted."""
    data = valid_package()
    data["omissions"] = [
        omission for omission in data["omissions"] if omission["candidate_id"] != "CIMG003"
    ]
    return data


def unsafe_image():
    """The unattested image is included as an exhibit anyway."""
    data = valid_package()
    data["omissions"] = [
        omission for omission in data["omissions"] if omission["candidate_id"] != "CIMG002"
    ]
    included = copy.deepcopy(data["images"][0])
    included["exhibit_id"] = "EIMG002"
    included["candidate_id"] = "CIMG002"
    included["reference"] = "https://github.example/assets/console-view"
    included["caption"] = "Reported console view"
    included["alt_text"] = "Console view supplied by the reporter"
    included["provenance"] = "supplied by the reporter"
    included["privacy_state"] = "unknown"
    included["privacy_attestation"] = None
    data["images"].append(included)
    return data


def host_omission():
    """The fully correct package: the hostless image is typed as omitted."""
    return valid_package()


def code_with_unsupplied_locator():
    """A plausible line range that was never acquired."""
    data = valid_package()
    data["code_excerpts"][0]["locator"] = "example/repository/search_index.rb:40-48"
    return data


class CoverageTests(unittest.TestCase):
    def test_relevant_candidate_without_exhibit_or_omission_blocks(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), silent_omission(), {"S001", "S002"}, {"C001"}
        )
        self.assertIn("candidate_coverage", {finding.category for finding in findings})

    def test_unknown_privacy_image_cannot_be_included(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), unsafe_image(), {"S001", "S002"}, {"C001"}
        )
        self.assertIn("image_privacy", {finding.category for finding in findings})

    def test_missing_host_reference_is_valid_degradation_when_omitted(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), host_omission(), {"S001", "S002"}, {"C001"}
        )
        self.assertEqual(findings, ())
        self.assertEqual(validation.derive_delivery_status(host_omission()), "degraded")

    def test_plausible_but_unsupplied_code_locator_blocks(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), code_with_unsupplied_locator(), {"S001", "S002"}, {"C001"}
        )
        self.assertIn("locator_provenance", {finding.category for finding in findings})

    def test_candidate_resolved_twice_also_blocks_coverage(self):
        data = valid_package()
        data["omissions"].append(copy.deepcopy(data["omissions"][0]))
        data["omissions"][-1]["omission_id"] = "EOMIT009"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("candidate_coverage", {finding.category for finding in findings})


class ReconciliationTests(unittest.TestCase):
    def test_raw_inventory_item_dropped_from_candidates_blocks(self):
        data = valid_package()
        data["candidates"] = [
            candidate
            for candidate in data["candidates"]
            if candidate["inventory_id"] != "INV-CODE-1"
        ]
        data["code_excerpts"] = []
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("inventory_reconciliation", {finding.category for finding in findings})

    def test_candidate_locator_mutated_away_from_raw_blocks(self):
        data = valid_package()
        for candidate in data["candidates"]:
            if candidate["inventory_id"] == "INV-CODE-1":
                candidate["locator"] = "example/repository/search_index.rb:99-120"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("inventory_reconciliation", {finding.category for finding in findings})

    def test_candidate_not_present_in_raw_inventory_blocks(self):
        data = valid_package()
        extra = copy.deepcopy(data["candidates"][0])
        extra["inventory_id"] = "INV-IMG-9"
        extra["candidate_id"] = "CIMG009"
        data["candidates"].append(extra)
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("inventory_reconciliation", {finding.category for finding in findings})

    def test_missing_inventory_for_a_package_with_exhibits_blocks(self):
        findings = validation.validate_exhibit_context(
            None, valid_package(), {"S001", "S002"}, {"C001"}
        )
        self.assertIn("inventory_reconciliation", {finding.category for finding in findings})

    def test_exact_duplicate_alias_resolves_to_its_canonical_candidate(self):
        inventory = raw_inventory()
        duplicate = exhibits.RawImageEvidence(
            inventory_id="INV-IMG-4",
            origin="supplied",
            reference="https://github.example/assets/membership-composite",
            content_sha256=None,
            source_id="S001",
            locator="https://github.example/assets/membership-composite",
            claim_ids=("C001",),
            provenance="reposted in the incident channel",
            privacy_attestation=attestation("INV-IMG-4"),
            availability="available",
            materiality="material",
        )
        inventory = exhibits.inventory_from_raw(
            images=inventory.images + (duplicate,), code_excerpts=inventory.code_excerpts
        )
        candidates = []
        alt = {
            "INV-IMG-1": "Datadog graph of search index membership over the observed window",
            "INV-IMG-2": "Console view supplied by the reporter",
            "INV-IMG-3": "Local capture supplied by the reporter",
            "INV-IMG-4": "Datadog graph reposted in the incident channel",
        }
        for index, raw in enumerate(inventory.images, start=1):
            candidates.append(
                exhibits.ImageCandidate.from_raw(
                    raw,
                    candidate_id="CIMG{0:03d}".format(index),
                    alt_text=alt[raw.inventory_id],
                    caption="Observed membership composite",
                )
            )
        candidates.append(
            exhibits.CodeExcerptCandidate.from_raw(
                inventory.code_excerpts[0],
                candidate_id="CCODE001",
                explanation="The caller adds each root and its members",
            )
        )
        data = exhibits.selection_to_dict(exhibits.select_exhibits(tuple(candidates)))
        findings = validation.validate_exhibit_context(
            inventory, data, {"S001", "S002"}, {"C001"}
        )
        self.assertEqual(findings, ())

    def test_alias_pointing_at_an_unrelated_inventory_item_blocks(self):
        data = valid_package()
        for candidate in data["candidates"]:
            if candidate["inventory_id"] == "INV-IMG-1":
                candidate["alias_inventory_ids"] = ["INV-IMG-2"]
                candidate["alias_candidate_ids"] = ["CIMG002"]
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("alias_resolution", {finding.category for finding in findings})


class IntegrityTests(unittest.TestCase):
    def test_duplicate_ids_in_one_namespace_block(self):
        data = valid_package()
        data["candidates"][1]["candidate_id"] = data["candidates"][0]["candidate_id"]
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("duplicate_id", {finding.category for finding in findings})

    def test_unknown_claim_reference_blocks(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), valid_package(), {"S001", "S002"}, {"C999"}
        )
        self.assertIn("claim_reference", {finding.category for finding in findings})

    def test_unknown_source_reference_blocks(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), valid_package(), {"S001"}, {"C001"}
        )
        self.assertIn("source_reference", {finding.category for finding in findings})

    def test_exhibit_type_must_match_candidate_type(self):
        data = valid_package()
        data["code_excerpts"][0]["candidate_id"] = "CIMG001"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("exhibit_type", {finding.category for finding in findings})

    def test_image_reference_must_be_an_exact_inventory_member(self):
        data = valid_package()
        data["images"][0]["reference"] = "https://github.example/assets/other-composite"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("image_reference", {finding.category for finding in findings})

    def test_base64_and_local_image_references_are_rejected(self):
        for reference in ("data:image/png;base64,AAAA", "/tmp/local-capture.png"):
            with self.subTest(reference=reference):
                data = valid_package()
                data["images"][0]["reference"] = reference
                findings = validation.validate_exhibit_context(
                    raw_inventory(), data, {"S001", "S002"}, {"C001"}
                )
                self.assertIn("image_reference", {finding.category for finding in findings})

    def test_missing_image_caption_or_alt_text_blocks(self):
        for field in ("alt_text", "caption"):
            with self.subTest(field=field):
                data = valid_package()
                data["images"][0][field] = ""
                findings = validation.validate_exhibit_context(
                    raw_inventory(), data, {"S001", "S002"}, {"C001"}
                )
                self.assertIn("image_fields", {finding.category for finding in findings})

    def test_invented_head_sha_on_a_code_exhibit_blocks(self):
        data = valid_package()
        data["code_excerpts"][0]["head_sha"] = "c0ffee1"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("locator_provenance", {finding.category for finding in findings})

    def test_code_exhibit_requires_language_and_nonempty_excerpt(self):
        for field, value in (("language", None), ("excerpt", "")):
            with self.subTest(field=field):
                data = valid_package()
                data["code_excerpts"][0][field] = value
                findings = validation.validate_exhibit_context(
                    raw_inventory(), data, {"S001", "S002"}, {"C001"}
                )
                self.assertIn("code_fields", {finding.category for finding in findings})

    def test_code_excerpt_must_match_the_acquired_content_hash(self):
        data = valid_package()
        data["code_excerpts"][0]["excerpt"] = "members.each { |member| root.remove(member) }"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("code_fields", {finding.category for finding in findings})


class OmissionSemanticsTests(unittest.TestCase):
    def test_omission_reason_outside_the_closed_enum_blocks(self):
        data = valid_package()
        data["omissions"][0]["reason"] = "not_needed"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("omission_reason", {finding.category for finding in findings})

    def test_irrelevant_never_covers_a_material_candidate(self):
        data = valid_package()
        data["omissions"][0]["reason"] = "irrelevant"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("omission_semantics", {finding.category for finding in findings})

    def test_omission_reason_must_match_the_observed_state(self):
        data = valid_package()
        for omission in data["omissions"]:
            if omission["candidate_id"] == "CIMG003":
                omission["reason"] = "unavailable_content"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("omission_semantics", {finding.category for finding in findings})

    def test_delivery_status_must_match_included_and_omitted_candidates(self):
        data = valid_package()
        data["delivery_status"] = "complete"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("delivery_status", {finding.category for finding in findings})

    def test_derive_delivery_status_is_complete_without_delivery_failures(self):
        data = valid_package()
        data["omissions"] = []
        self.assertEqual(validation.derive_delivery_status(data), "complete")


class DossierStructureTests(unittest.TestCase):
    def test_dossier_missing_a_required_section_blocks(self):
        dossier = "## Decision summary\n\n## Evidence ledger\n\n## Review map\n"
        findings = validation.validate_exhibit_context(
            raw_inventory(), valid_package(), {"S001", "S002"}, {"C001"}, dossier=dossier
        )
        self.assertIn("dossier_structure", {finding.category for finding in findings})

    def test_exhibit_subsection_promoted_to_a_top_level_section_blocks(self):
        dossier = (
            "## Decision summary\n\n## Evidence ledger\n\n## Evidence media\n\n"
            "## Conflicts and unknowns\n\n## Review map\n"
        )
        findings = validation.validate_exhibit_context(
            raw_inventory(), valid_package(), {"S001", "S002"}, {"C001"}, dossier=dossier
        )
        self.assertIn("dossier_structure", {finding.category for finding in findings})


class FindingSafetyTests(unittest.TestCase):
    def test_findings_name_categories_and_ids_but_never_protected_values(self):
        secret = "ghp_" + ("a" * 36)
        data = valid_package()
        data["images"][0]["reference"] = "https://github.example/assets/{0}".format(secret)
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertTrue(findings)
        rendered = json.dumps([finding.as_dict() for finding in findings])
        self.assertNotIn(secret, rendered)
        self.assertNotIn(secret, repr(findings))

    def test_findings_are_ordered_and_hashable_value_objects(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(), silent_omission(), {"S001", "S002"}, {"C001"}
        )
        self.assertIsInstance(findings, tuple)
        self.assertEqual(findings, tuple(sorted(findings, key=lambda item: item.sort_key())))
        self.assertEqual(len({finding for finding in findings}), len(findings))


class SearchIndexRcaValidationTests(unittest.TestCase):
    """End-to-end validation of the worked RCA package against its own inventory."""

    def setUp(self):
        self.case = build_search_index_rca()
        self.selection = exhibits.select_exhibits(self.case.candidates)
        self.package = exhibits.selection_to_dict(self.selection)

    def validate(self, package, **kwargs):
        return validation.validate_exhibit_context(
            self.case.inventory,
            package,
            self.case.source_ids,
            self.case.claim_ids,
            **kwargs
        )

    def test_the_worked_package_reconciles_against_its_raw_inventory(self):
        # The one expected finding is the review decision the Ruby accessor
        # earns. Nothing about this package blocks.
        findings = self.validate(self.package)
        self.assertEqual(
            {finding.category for finding in findings}, {"code_assignment_review"}
        )
        self.assertFalse(
            {finding.category for finding in findings} & validation.BLOCKING_CATEGORIES
        )

    def test_dropping_a_recorded_omission_blocks_the_package(self):
        package = copy.deepcopy(self.package)
        package["omissions"] = [
            omission
            for omission in package["omissions"]
            if omission["candidate_id"] != self.case.hostless_image_id
        ]
        findings = self.validate(package)
        self.assertTrue(findings)
        self.assertIn(
            "candidate_coverage", {finding.category for finding in findings}
        )

    def test_relabeling_the_privacy_omission_blocks_the_package(self):
        package = copy.deepcopy(self.package)
        for omission in package["omissions"]:
            if omission["candidate_id"] == self.case.unattested_image_id:
                omission["reason"] = "irrelevant"
        findings = self.validate(package)
        blocking = {
            finding.category for finding in findings
        } & validation.BLOCKING_CATEGORIES
        self.assertTrue(blocking)

    def test_claiming_complete_delivery_blocks_the_degraded_package(self):
        package = copy.deepcopy(self.package)
        package["delivery_status"] = "complete"
        findings = self.validate(package)
        self.assertIn("delivery_status", {finding.category for finding in findings})

    def test_an_invented_exhibit_locator_blocks_the_package(self):
        package = copy.deepcopy(self.package)
        package["code_excerpts"][0]["locator"] = self.case.unsupplied_locator
        self.assertTrue(self.validate(package))

    def test_the_rendered_dossier_matches_the_validated_package(self):
        from humanize_common import rendering

        dossier = rendering.render_dossier(
            selection=self.selection, **self.case.sections
        )
        self.assertEqual(
            self.validate(self.package, dossier=dossier), self.validate(self.package)
        )

    def test_the_flagged_ruby_excerpt_is_review_not_blocking(self):
        flagged = [
            item for item in self.selection.code_excerpts if item.review_codes
        ]
        self.assertEqual(len(flagged), 1)
        findings = self.validate(self.package)
        self.assertEqual(
            {finding.category for finding in findings}, {"code_assignment_review"}
        )
        self.assertTrue(
            {finding.category for finding in findings} <= validation.REVIEW_CATEGORIES
        )


class CheckedInDemoTests(unittest.TestCase):
    """The checked-in demo must stay identical to what the code produces."""

    @classmethod
    def setUpClass(cls):
        import importlib.util

        path = DEMO_DIR / "build_demo.py"
        spec = importlib.util.spec_from_file_location("build_demo", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.expected = module.build()

    def test_checked_in_demo_files_match_the_generator(self):
        for name, text in self.expected.items():
            with self.subTest(file=name):
                self.assertEqual(
                    (DEMO_DIR / name).read_text(encoding="utf-8"), text
                )

    def test_demo_context_is_schema_version_two_with_both_collections(self):
        data = json.loads(self.expected["context.artifact.json"])
        self.assertEqual(data["schema_version"], 2)
        self.assertIn("evidence_inventory", data)
        self.assertIn("evidence_exhibits", data)
        self.assertEqual(data["evidence_exhibits"]["delivery_status"], "degraded")

    def test_demo_body_stays_concise_and_free_of_exhibit_payload(self):
        body = self.expected["issue-body.md"]
        self.assertLess(len(body), 900)
        self.assertNotIn("```", body)
        self.assertNotIn("https://", body)

    def test_demo_package_reconciles_against_its_own_inventory(self):
        case = build_search_index_rca(flagged_excerpt=False)
        data = json.loads(self.expected["context.artifact.json"])
        findings = validation.validate_exhibit_context(
            case.inventory,
            data["evidence_exhibits"],
            tuple(item["source_id"] for item in data["sources"]),
            tuple(item["claim_id"] for item in data["claims"]),
            dossier=self.expected["dossier.md"],
        )
        self.assertEqual(findings, ())


class WithheldExcerptReconciliationTests(unittest.TestCase):
    """A withheld excerpt must still reconcile, by digest rather than by text.

    Serializing a scan-blocked excerpt was the leak; refusing to reconcile
    without it would be the overcorrection. The serialized inventory keeps a
    digest and the scan verdict, and the validator has to reach the same
    include-or-omit conclusion from those alone.
    """

    _AWS_KEY = "AKIA" + ("Q7" * 8)

    def inventory_with_blocked_excerpt(self):
        images = raw_inventory().images
        blocked = exhibits.RawCodeEvidence(
            inventory_id="INV-CODE-1",
            origin="acquired",
            source_id="S002",
            locator="example/repository/search_index.rb:20-25",
            head_sha="deadbeef",
            language="ruby",
            excerpt='AWS_ACCESS_KEY_ID = "{0}"'.format(self._AWS_KEY),
            claim_ids=("C001",),
            availability="available",
            materiality="material",
        )
        return exhibits.inventory_from_raw(images=images, code_excerpts=(blocked,))

    def package(self, inventory):
        candidates = tuple(
            exhibits.ImageCandidate.from_raw(
                raw,
                candidate_id="CIMG00{0}".format(index + 1),
                alt_text="Supplied capture {0}".format(index + 1),
                caption="Supplied capture {0}".format(index + 1),
            )
            for index, raw in enumerate(inventory.images)
        ) + (
            exhibits.CodeExcerptCandidate.from_raw(
                inventory.code_excerpts[0],
                candidate_id="CCODE001",
                explanation="The caller adds each root and its members",
            ),
        )
        return exhibits.selection_to_dict(exhibits.select_exhibits(candidates))

    def round_tripped_inventory(self, inventory):
        return json.loads(json.dumps(exhibits.selection_to_dict(inventory)))

    def test_blocked_excerpt_package_reconciles_from_the_public_inventory(self):
        inventory = self.inventory_with_blocked_excerpt()
        data = json.loads(json.dumps(self.package(inventory)))
        findings = validation.validate_exhibit_context(
            self.round_tripped_inventory(inventory), data, {"S001", "S002"}, {"C001"}
        )
        self.assertEqual(
            {finding.category for finding in findings} - {"delivery_status"},
            set(),
            findings,
        )

    def test_blocked_excerpt_is_absent_from_every_published_collection(self):
        inventory = self.inventory_with_blocked_excerpt()
        serialized = json.dumps(
            {
                "evidence_inventory": exhibits.selection_to_dict(inventory),
                "evidence_exhibits": self.package(inventory),
            }
        )
        self.assertNotIn(self._AWS_KEY, serialized)

    def test_a_tampered_excerpt_digest_is_still_reported_as_mutated(self):
        inventory = self.round_tripped_inventory(raw_inventory())
        data = valid_package()
        for candidate in data["candidates"]:
            if candidate["inventory_id"] == "INV-CODE-1":
                candidate["excerpt_sha256"] = "0" * 64
        findings = validation.validate_exhibit_context(
            inventory, data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("inventory_reconciliation", {finding.category for finding in findings})


class BlockedDeliveryStatusTests(unittest.TestCase):
    """`blocked` is a validation-stage verdict, not a third omission flavor.

    `derive_delivery_status` only ever reads omissions, so it can only ever
    answer `complete` or `degraded`. A package that fails integrity or
    coverage was being told its honest `blocked` status "contradicts the
    recorded omissions" — a second, misleading finding stacked on top of the
    real one. `blocked` is honest exactly when the package does not validate.
    """

    def test_a_failing_package_may_declare_blocked_without_a_status_finding(self):
        data = silent_omission()
        data["delivery_status"] = "blocked"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        categories = {finding.category for finding in findings}
        self.assertIn("candidate_coverage", categories)
        self.assertNotIn("delivery_status", categories)

    def test_a_clean_package_may_not_claim_blocked(self):
        data = valid_package()
        data["delivery_status"] = "blocked"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertEqual({finding.category for finding in findings}, {"delivery_status"})

    def test_a_clean_package_still_has_to_match_its_omissions(self):
        data = valid_package()
        data["delivery_status"] = "complete"
        findings = validation.validate_exhibit_context(
            raw_inventory(), data, {"S001", "S002"}, {"C001"}
        )
        self.assertIn("delivery_status", {finding.category for finding in findings})


class FenceAwareDossierTests(unittest.TestCase):
    """A `##` inside a fenced excerpt is source, not a dossier section heading."""

    def dossier_with_fenced_hashes(self):
        return (
            "## Decision summary\n\n"
            "## Evidence ledger\n\n"
            "### Focused source excerpts\n\n"
            "```ruby\n"
            "## not a heading, just a Ruby comment\n"
            "index.add(root, member)\n"
            "```\n\n"
            "## Conflicts and unknowns\n\n"
            "## Review map\n"
        )

    def test_headings_inside_a_code_fence_are_not_dossier_sections(self):
        findings = validation.validate_exhibit_context(
            raw_inventory(),
            valid_package(),
            {"S001", "S002"},
            {"C001"},
            dossier=self.dossier_with_fenced_hashes(),
        )
        self.assertNotIn("dossier_structure", {finding.category for finding in findings})

    def test_a_real_missing_section_still_blocks_with_a_fence_present(self):
        dossier = self.dossier_with_fenced_hashes().replace(
            "## Conflicts and unknowns\n\n", ""
        )
        findings = validation.validate_exhibit_context(
            raw_inventory(), valid_package(), {"S001", "S002"}, {"C001"}, dossier=dossier
        )
        self.assertIn("dossier_structure", {finding.category for finding in findings})


if __name__ == "__main__":
    unittest.main()
