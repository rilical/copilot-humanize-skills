"""Tests for deterministic dossier rendering of evidence exhibits."""

from __future__ import annotations

import unittest

from tests.fixtures import REPO_ROOT, add_runtime_to_syspath

add_runtime_to_syspath()

SKILLS_ROOT = REPO_ROOT / ".github" / "skills"

from humanize_common import exhibits  # noqa: E402
from humanize_common import rendering  # noqa: E402

from tests.fixtures.search_index_rca import build_search_index_rca  # noqa: E402


# --- Fixture helpers -------------------------------------------------------


def attestation(inventory_id, *, state="safe", authority="human"):
    return exhibits.ImagePrivacyAttestation(
        inventory_id=inventory_id,
        state=state,
        authority=authority,
        reference="attestation-{0}".format(inventory_id),
        reviewed_at="2026-08-12T00:00:00Z",
    )


def image_candidate(
    candidate_id="CIMG001",
    *,
    inventory_id=None,
    privacy_state="safe",
    reference="https://github.example/assets/membership-composite",
    materiality="material",
    availability="available",
    caption="Observed membership composite",
    claim_ids=("C001",),
):
    inventory_id = inventory_id or candidate_id
    privacy_attestation = None
    if privacy_state == "safe":
        privacy_attestation = attestation(inventory_id)
    locator = reference if reference is not None else "local-only:{0}".format(candidate_id)
    return exhibits.ImageCandidate(
        inventory_id=inventory_id,
        candidate_id=candidate_id,
        source_id="S001",
        origin="supplied",
        reference=reference,
        locator=locator,
        normalized_locator=exhibits.normalize_locator("image", locator, reference=reference),
        content_sha256=None,
        claim_ids=claim_ids,
        materiality=materiality,
        privacy_state=privacy_state,
        availability=availability,
        alt_text="Datadog graph of search index membership over the observed window",
        caption=caption,
        provenance="Datadog; supplied query and time window",
        limitations=("shows temporal correlation only",),
        privacy_attestation=privacy_attestation,
        scan_codes=(),
    )


def code_candidate(
    candidate_id="CCODE001",
    *,
    inventory_id=None,
    locator="example/repository/search_index.rb:20-25",
    excerpt="members.each { |member| root.add(member) }",
    materiality="material",
    availability="available",
    privacy_state="safe",
    scan_codes=(),
    claim_ids=("C002",),
):
    inventory_id = inventory_id or candidate_id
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


def complete_selection():
    return exhibits.select_exhibits((image_candidate(), code_candidate()))


def sections():
    return {
        "decision_summary": "Membership growth is observed; the cause remains unconfirmed.",
        "claim_lines": (
            "C001 observed: membership rose during the observed window.",
            "C002 observed: the caller adds each root and its members.",
        ),
        "conflicts_and_unknowns": ("Unknown: whether the caller runs in production.",),
        "review_map": ("Start with the membership write path.",),
    }


class DossierStructureTests(unittest.TestCase):
    def test_dossier_preserves_four_top_level_sections_and_nests_exhibits(self):
        dossier = rendering.render_dossier(selection=complete_selection(), **sections())
        self.assertEqual(
            [line for line in dossier.splitlines() if line.startswith("## ")],
            [
                "## Decision summary",
                "## Evidence ledger",
                "## Conflicts and unknowns",
                "## Review map",
            ],
        )
        self.assertIn("### Evidence media", dossier)
        self.assertIn("### Focused source excerpts", dossier)

    def test_renderer_uses_supplied_caption_locator_and_code_only(self):
        dossier = rendering.render_dossier(selection=complete_selection(), **sections())
        self.assertIn("Observed membership composite", dossier)
        self.assertIn("search_index.rb:20-25@", dossier)
        self.assertNotIn("sanitized image", dossier)

    def test_default_section_names_match_rendered_headings(self):
        self.assertEqual(
            rendering.DOSSIER_SECTIONS_DEFAULT,
            (
                "Decision summary",
                "Evidence ledger",
                "Conflicts and unknowns",
                "Review map",
            ),
        )

    def test_exhibit_subsections_nest_inside_the_evidence_ledger(self):
        dossier = rendering.render_dossier(selection=complete_selection(), **sections())
        lines = dossier.splitlines()
        ledger = lines.index("## Evidence ledger")
        conflicts = lines.index("## Conflicts and unknowns")
        for heading in ("### Evidence media", "### Focused source excerpts"):
            self.assertTrue(ledger < lines.index(heading) < conflicts, heading)

    def test_sections_without_exhibits_emit_no_empty_headings(self):
        selection = exhibits.ExhibitSelection(
            candidates=(),
            images=(),
            code_excerpts=(),
            omissions=(),
            delivery_status="complete",
        )
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertNotIn("### Evidence media", dossier)
        self.assertNotIn("### Focused source excerpts", dossier)
        self.assertNotIn("\n\n\n", dossier)


class ExhibitRenderingTests(unittest.TestCase):
    def test_image_exhibit_renders_alt_text_reference_provenance_and_claims(self):
        dossier = rendering.render_dossier(selection=complete_selection(), **sections())
        self.assertIn(
            "![Datadog graph of search index membership over the observed window]"
            "(https://github.example/assets/membership-composite)",
            dossier,
        )
        self.assertIn("Provenance: Datadog; supplied query and time window", dossier)
        self.assertIn("Supports: C001", dossier)
        self.assertIn("Limitation: shows temporal correlation only", dossier)

    def test_code_exhibit_renders_language_fence_and_supplied_excerpt(self):
        dossier = rendering.render_dossier(selection=complete_selection(), **sections())
        self.assertIn("```ruby\nmembers.each { |member| root.add(member) }\n```", dossier)
        self.assertIn("The caller adds each root and its members", dossier)

    def test_code_fence_is_longer_than_any_backtick_run_in_the_excerpt(self):
        excerpt = "value = `id`\nother = ```nested```"
        selection = exhibits.select_exhibits((code_candidate(excerpt=excerpt),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertIn("````ruby\n" + excerpt + "\n````", dossier)

    def test_code_review_codes_are_surfaced_not_hidden(self):
        excerpt = "access_token = fetch_token(account)"
        _, codes = _scan(excerpt)
        self.assertIn("sensitive_assignment_review", codes)
        selection = exhibits.select_exhibits((code_candidate(excerpt=excerpt, scan_codes=codes),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertIn("sensitive_assignment_review", dossier)

    def test_renderer_never_emits_a_local_path_for_an_unresolvable_reference(self):
        candidate = image_candidate(reference=None)
        selection = exhibits.select_exhibits((candidate,))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertNotIn("local-only:", dossier)
        self.assertIn("unsupported_host_reference", dossier)


class OmissionRenderingTests(unittest.TestCase):
    def test_image_omission_renders_id_reason_claims_and_safe_detail(self):
        selection = exhibits.select_exhibits((image_candidate(privacy_state="unknown"),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertIn("### Evidence media", dossier)
        self.assertIn("EOMIT001", dossier)
        self.assertIn("privacy_blocked", dossier)
        self.assertIn("C001", dossier)
        self.assertNotIn("![", dossier)

    def test_code_omission_renders_in_the_focused_source_excerpt_subsection(self):
        selection = exhibits.select_exhibits((code_candidate(availability="unavailable"),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertIn("### Focused source excerpts", dossier)
        self.assertNotIn("### Evidence media", dossier)
        self.assertIn("unavailable_content", dossier)

    def test_renderer_emits_no_placeholder_or_attachment_success_language(self):
        selection = exhibits.select_exhibits(
            (image_candidate(privacy_state="unknown"), code_candidate())
        )
        dossier = rendering.render_dossier(selection=selection, **sections())
        for banned in ("TODO", "screenshot pending", "attached", "uploaded", "redacted"):
            self.assertNotIn(banned, dossier.lower())

    def test_degraded_delivery_status_is_stated_without_success_language(self):
        selection = exhibits.select_exhibits((image_candidate(privacy_state="unknown"),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        self.assertIn("degraded", dossier)


class SearchIndexRcaRenderingTests(unittest.TestCase):
    """The worked RCA case must survive rendering with its evidence intact."""

    def setUp(self):
        self.case = build_search_index_rca()
        self.selection = exhibits.select_exhibits(self.case.candidates)
        self.dossier = rendering.render_dossier(
            selection=self.selection, **self.case.sections
        )

    def test_aug_11_rca_preserves_datadog_and_focused_ruby_evidence(self):
        self.assertIn("### Evidence media", self.dossier)
        self.assertIn("about 56 roots", self.dossier)
        self.assertIn("roughly 24.8k members", self.dossier)
        self.assertGreaterEqual(self.dossier.count("```ruby"), 2)
        self.assertLess(len(self.case.issue_body), 900)

    def test_rca_dossier_keeps_the_four_top_level_sections(self):
        self.assertEqual(
            [line for line in self.dossier.splitlines() if line.startswith("## ")],
            [
                "## Decision summary",
                "## Evidence ledger",
                "## Conflicts and unknowns",
                "## Review map",
            ],
        )

    def test_rca_dossier_states_both_delivery_failures_by_reason(self):
        self.assertEqual(self.selection.delivery_status, "degraded")
        self.assertIn("privacy_blocked", self.dossier)
        self.assertIn("unsupported_host_reference", self.dossier)

    def test_rca_dossier_fabricates_no_locator_caption_or_outcome(self):
        supplied = {item.locator for item in self.case.raw_images}
        supplied |= {item.locator for item in self.case.raw_code}
        for line in self.dossier.splitlines():
            if "search_index.rb" in line:
                with self.subTest(line=line):
                    self.assertTrue(
                        any(locator in line for locator in supplied), line
                    )
        for banned in ("TODO", "screenshot pending", "uploaded", "attached"):
            with self.subTest(banned=banned):
                self.assertNotIn(banned, self.dossier.lower())

    def test_rca_body_stays_concise_and_carries_no_exhibit_payload(self):
        body = self.case.issue_body
        self.assertLess(len(body), 900)
        self.assertNotIn("```ruby", body)
        self.assertNotIn("https://", body)


class PublicContractTests(unittest.TestCase):
    """The public skills must state the exhibit contract in reviewer-facing terms."""

    def skill(self, name):
        return (SKILLS_ROOT / name / "SKILL.md").read_text(encoding="utf-8")

    def profiles(self, name):
        return (SKILLS_ROOT / name / "references" / "profiles.md").read_text(
            encoding="utf-8"
        )

    def surfaces(self):
        for name in ("humanize-issue", "humanize-pr"):
            yield name + "/SKILL.md", self.skill(name)
            yield name + "/references/profiles.md", self.profiles(name)

    def test_dossier_subsection_names_are_published(self):
        for label, text in self.surfaces():
            with self.subTest(surface=label):
                self.assertIn("Evidence media", text)
                self.assertIn("Focused source excerpts", text)

    def test_omission_reason_vocabulary_is_published(self):
        for label, text in self.surfaces():
            with self.subTest(surface=label):
                self.assertIn("privacy_blocked", text)
                self.assertIn("unsupported_host_reference", text)

    def test_skills_require_a_raw_candidate_inventory_first(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                text = self.skill(name)
                self.assertIn("inventory", text.lower())
                self.assertIn("omitted", text.lower())

    def test_skills_deny_model_visual_judgment_as_authority(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                text = self.skill(name).lower()
                self.assertIn("attest", text)

    def test_skills_still_require_a_concise_human_body(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                self.assertIn("concise", self.skill(name).lower())

    def test_skills_still_prohibit_attachment_and_publication(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                text = self.skill(name).lower()
                self.assertIn("never attach", text)
                self.assertIn("draft only", text)

    def test_project_docs_describe_the_exhibit_context(self):
        docs = (
            REPO_ROOT / "README.md",
            REPO_ROOT / "pr-readability-skill" / "README.md",
        )
        for path in docs:
            with self.subTest(doc=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("evidence_inventory", text)
                self.assertIn("evidence_exhibits", text)

    def test_reference_docs_state_validation_limits(self):
        text = (REPO_ROOT / "pr-readability-skill" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("schema_version", text)
        self.assertIn("claim_id", text)
        self.assertIn("reconcil", text.lower())
        self.assertIn("relevance", text.lower())

    def test_public_docs_do_not_publish_an_unreachable_omission_reason(self):
        # `deduplicate_candidates` coalesces exact duplicates into the
        # canonical candidate, so no survivorless copy is left to omit and
        # `redundant` can never be produced. Publishing it told a drafter to
        # author an omission the validator rejects as a silent defect.
        self.assertNotIn("redundant", exhibits.OMISSION_REASONS)
        for label, text in self.surfaces():
            with self.subTest(surface=label):
                self.assertNotIn("redundant", text)
                self.assertNotIn("survivorless", text)

    def test_skills_require_a_materiality_classification(self):
        for name in ("humanize-issue", "humanize-pr"):
            with self.subTest(skill=name):
                text = self.skill(name).lower()
                self.assertIn("material", text)
                self.assertIn("undetermined", text)


class ExcerptFidelityTests(unittest.TestCase):
    """A rendered fence is a quotation, and a quotation is byte-for-byte.

    Dossier-wide blank-line collapsing ran over every line the renderer had
    already produced, including the lines split out of an excerpt, so two
    consecutive blank lines inside quoted source silently became one. That
    is a mutation of evidence performed by a cosmetic pass.
    """

    def body(self, excerpt):
        selection = exhibits.select_exhibits((code_candidate(excerpt=excerpt),))
        dossier = rendering.render_dossier(selection=selection, **sections())
        lines = dossier.split("\n")
        opening = next(
            index for index, line in enumerate(lines) if line.startswith("```")
        )
        closing = next(
            index
            for index, line in enumerate(lines)
            if index > opening and line.startswith("```")
        )
        return "\n".join(lines[opening + 1 : closing])

    def test_consecutive_blank_lines_inside_an_excerpt_survive(self):
        excerpt = "def index\n\n\n  @index ||= Index.new\nend"
        self.assertEqual(self.body(excerpt), excerpt)

    def test_trailing_blank_lines_inside_an_excerpt_survive(self):
        excerpt = "first_line\n\n\nlast_line"
        self.assertEqual(self.body(excerpt), excerpt)

    def test_dossier_prose_is_still_collapsed_around_the_fence(self):
        dossier = rendering.render_dossier(
            selection=exhibits.select_exhibits((code_candidate(),)), **sections()
        )
        self.assertNotIn("\n\n\n", dossier)


def _scan(text):
    from humanize_common import humanize_runtime

    return humanize_runtime.scan_code_excerpt(text)


if __name__ == "__main__":
    unittest.main()
