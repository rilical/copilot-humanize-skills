"""A sanitized, worked search-index RCA case for evidence-exhibit tests.

Every value here is synthetic. The shape is drawn from a real class of
investigation — a search index whose root count and member count both grew
across an observed window, with a Datadog composite as the only visual
evidence and two focused Ruby excerpts as the only mechanism evidence — but
no organization, host, repository, dashboard, person, or production system
is named or implied, and the numbers describe this fixture alone.

The case is deliberately awkward, because that is where the interesting
behavior lives:

- one image is attested safe by a human and belongs in the package;
- one image has no attestation at all, so it is `privacy_blocked` — an
  unknown privacy state is not a safe one, and nothing here ever looks at
  an image to decide;
- one image has no resolvable HTTPS reference, so it is
  `unsupported_host_reference` rather than a guessed or completed URL;
- one image is a byte-identical resubmission of the first, which coalesces
  by identical normalized locator only, never by visual similarity;
- two Ruby excerpts carry the mechanism, one of which contains a perfectly
  legitimate `config.fetch(:index_secret)` assignment that must surface as
  a review finding rather than be silently dropped or silently passed.

The resulting delivery status is `degraded`, which is the honest outcome:
material evidence existed that could not be delivered.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

from tests.fixtures import add_runtime_to_syspath

add_runtime_to_syspath()

from humanize_common import exhibits  # noqa: E402

HEAD_SHA = "deadbeef"
CALLER_LOCATOR = "example/repository/search_index.rb:20-25"
CHAINING_LOCATOR = "example/repository/search_index.rb:41-46"

# A locator that reads exactly like the two above and is not in the
# inventory. Reconciliation must reject it on identity, not on plausibility.
UNSUPPLIED_LOCATOR = "example/repository/search_index.rb:58-63"

COMPOSITE_REFERENCE = "https://github.example/assets/index-membership-composite"


@dataclass(frozen=True)
class SearchIndexRcaCase:
    """One worked case: raw inventory, typed candidates, and drafted prose."""

    inventory: object
    candidates: Tuple
    sections: Dict[str, object]
    issue_title: str
    issue_body: str
    source_ids: Tuple[str, ...]
    claim_ids: Tuple[str, ...]

    attested_image_id: str
    unattested_image_id: str
    hostless_image_id: str
    duplicate_image_id: str
    attested_image_inventory_id: str
    duplicate_union_claim_ids: frozenset

    head_sha: str = HEAD_SHA
    caller_locator: str = CALLER_LOCATOR
    unsupplied_locator: str = UNSUPPLIED_LOCATOR

    @property
    def raw_images(self):
        return self.inventory.images

    @property
    def raw_code(self):
        return self.inventory.code_excerpts


def _attestation(inventory_id):
    return exhibits.ImagePrivacyAttestation(
        inventory_id=inventory_id,
        state="safe",
        authority="human",
        reference="attestation-{0}".format(inventory_id),
        reviewed_at="2026-08-11T18:40:00Z",
    )


# The chaining excerpt in two forms. The default reads a config key, which
# is ordinary Ruby and must surface as a review decision rather than be
# dropped or silently passed. The plain form drops that incidental read and
# keeps only the chaining, so a checked-in demo can exercise the exhibit path
# without also exercising the reviewer-decision path.
_CHAINING_EXCERPT_FLAGGED = (
    "def index\n"
    "  secret = config.fetch(:index_secret)\n"
    "  @index ||= Index.new(secret).chain(parent_index)\n"
    "end"
)
_CHAINING_EXCERPT_PLAIN = (
    "def index\n"
    "  @index ||= Index.new(index_config).chain(parent_index)\n"
    "end"
)


def _raw_inventory(flagged_excerpt=True):
    composite = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-COMPOSITE",
        origin="supplied",
        reference=COMPOSITE_REFERENCE,
        content_sha256=None,
        source_id="S-DASHBOARD",
        locator=COMPOSITE_REFERENCE,
        claim_ids=("C-ROOTS",),
        provenance="Datadog composite; supplied query and observed time window",
        privacy_attestation=_attestation("INV-IMG-COMPOSITE"),
        availability="available",
        materiality="material",
    )
    # Byte-identical resubmission of the composite, carrying a second claim.
    # Coalescing must union that claim rather than discard either copy.
    resubmitted = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-COMPOSITE-RESUBMIT",
        origin="supplied",
        reference=COMPOSITE_REFERENCE,
        content_sha256=None,
        source_id="S-DASHBOARD",
        locator=COMPOSITE_REFERENCE,
        claim_ids=("C-MEMBERS",),
        provenance="Datadog composite; supplied query and observed time window",
        privacy_attestation=_attestation("INV-IMG-COMPOSITE-RESUBMIT"),
        availability="available",
        materiality="material",
    )
    unattested = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-CONSOLE",
        origin="supplied",
        reference="https://github.example/assets/index-console-view",
        content_sha256=None,
        source_id="S-REPORT",
        locator="https://github.example/assets/index-console-view",
        claim_ids=("C-MEMBERS",),
        provenance="supplied by the reporter; no privacy review recorded",
        privacy_attestation=None,
        availability="available",
        materiality="material",
    )
    hostless = exhibits.RawImageEvidence(
        inventory_id="INV-IMG-LOCAL",
        origin="supplied",
        reference=None,
        content_sha256=None,
        source_id="S-REPORT",
        locator="local-only:INV-IMG-LOCAL",
        claim_ids=("C-ROOTS",),
        provenance="supplied by the reporter as a local capture",
        privacy_attestation=_attestation("INV-IMG-LOCAL"),
        availability="available",
        materiality="material",
    )
    caller = exhibits.RawCodeEvidence(
        inventory_id="INV-CODE-CALLER",
        origin="acquired",
        source_id="S-REPOSITORY",
        locator=CALLER_LOCATOR,
        head_sha=HEAD_SHA,
        language="ruby",
        excerpt=(
            "roots.each do |root|\n"
            "  members_for(root).each { |member| index.add(root, member) }\n"
            "end"
        ),
        claim_ids=("C-ROOTS",),
        availability="available",
        materiality="material",
    )
    chaining = exhibits.RawCodeEvidence(
        inventory_id="INV-CODE-CHAINING",
        origin="acquired",
        source_id="S-REPOSITORY",
        locator=CHAINING_LOCATOR,
        head_sha=HEAD_SHA,
        language="ruby",
        excerpt=(
            _CHAINING_EXCERPT_FLAGGED if flagged_excerpt else _CHAINING_EXCERPT_PLAIN
        ),
        claim_ids=("C-MEMBERS",),
        availability="available",
        materiality="material",
    )
    return exhibits.inventory_from_raw(
        images=(composite, resubmitted, unattested, hostless),
        code_excerpts=(caller, chaining),
    )


def _sections():
    return {
        "decision_summary": (
            "Index growth is observed across the window: about 56 roots and "
            "roughly 24.8k members in this fixture's sanitized extract. The "
            "chained write path is the leading mechanism and remains "
            "unconfirmed."
        ),
        "claim_lines": (
            "C-ROOTS observed: the extract covers about 56 roots at the end "
            "of the observed window.",
            "C-MEMBERS observed: those roots hold roughly 24.8k members in "
            "total, up from the start of the window.",
            "C-CHAIN inferred: chaining each index onto its parent would "
            "explain the member growth; no run confirms it.",
        ),
        "conflicts_and_unknowns": (
            "Unknown: whether the chained write path executes outside this "
            "fixture's extract.",
            "Unknown: the privacy state of the reporter's console capture; "
            "no attestation was supplied.",
            "Conflict: the report describes one capture that has no "
            "resolvable host reference, so its content was never seen.",
        ),
        "review_map": (
            "Start with the chained write in the index accessor, then the "
            "caller that fans members out per root.",
            "Treat the member count as an extract total, not a production "
            "or organization-wide measurement.",
        ),
    }


ISSUE_TITLE = "Search index membership grows across the observed window"

ISSUE_BODY = """## Summary

Across the observed window the sanitized extract holds about 56 roots and roughly 24.8k members, up from its start. The chained write path is the leading explanation and is not confirmed.

## Evidence / Context

A supplied Datadog composite shows the membership curve for the window (`observed`). Two focused excerpts from the indexing path are quoted in the reviewer dossier (`observed`). Two further captures were not delivered: one has no privacy attestation, one has no resolvable host reference. Neither was read or described.

## Requested outcome

- Confirm whether the chained write executes outside this extract.
- Supply a privacy attestation for the console capture, or confirm it should stay out.
- Decide whether the member total warrants a growth bound.
"""


def _candidates(inventory):
    """Build typed candidates with the draft-authored fields selection requires.

    `prepare_candidates` deliberately leaves `alt_text`/`caption`/`explanation`
    empty — they are drafted, not mechanical — so a material image prepared
    that way is omitted as `acquisition_limited` for a missing required field.
    This case supplies them, so the only omissions left are the interesting
    ones: privacy and host reference.
    """
    composite, resubmitted, unattested, hostless = inventory.images
    caller, chaining = inventory.code_excerpts
    return (
        exhibits.ImageCandidate.from_raw(
            composite,
            candidate_id="CIMG001",
            alt_text=(
                "Composite dashboard graph of index roots and members across "
                "the observed window"
            ),
            caption="Observed index membership composite",
        ),
        exhibits.ImageCandidate.from_raw(
            resubmitted,
            candidate_id="CIMG002",
            alt_text=(
                "Composite dashboard graph of index roots and members across "
                "the observed window"
            ),
            caption="Observed index membership composite",
        ),
        exhibits.ImageCandidate.from_raw(
            unattested,
            candidate_id="CIMG003",
            alt_text="Console view supplied by the reporter",
            caption="Reported console view",
        ),
        exhibits.ImageCandidate.from_raw(
            hostless,
            candidate_id="CIMG004",
            alt_text="Local capture supplied by the reporter",
            caption="Reported local capture",
        ),
        exhibits.CodeExcerptCandidate.from_raw(
            caller,
            candidate_id="CCODE001",
            explanation="The caller adds every member of every root to the index",
        ),
        exhibits.CodeExcerptCandidate.from_raw(
            chaining,
            candidate_id="CCODE002",
            explanation="The accessor chains each index onto its parent index",
        ),
    )


def build_search_index_rca(*, flagged_excerpt: bool = True) -> SearchIndexRcaCase:
    """Build the worked case: inventory, candidates, prose, and identifiers.

    `flagged_excerpt=False` swaps the chaining excerpt for one without the
    config read, so the checked-in demo can validate cleanly while the unit
    tests keep exercising the reviewer-decision path.
    """

    inventory = _raw_inventory(flagged_excerpt=flagged_excerpt)
    candidates = _candidates(inventory)
    return SearchIndexRcaCase(
        inventory=inventory,
        candidates=candidates,
        sections=_sections(),
        issue_title=ISSUE_TITLE,
        issue_body=ISSUE_BODY,
        source_ids=("S-DASHBOARD", "S-REPORT", "S-REPOSITORY"),
        claim_ids=("C-ROOTS", "C-MEMBERS", "C-CHAIN"),
        attested_image_id="CIMG001",
        unattested_image_id="CIMG003",
        hostless_image_id="CIMG004",
        duplicate_image_id="CIMG002",
        attested_image_inventory_id="INV-IMG-COMPOSITE",
        duplicate_union_claim_ids=frozenset({"C-ROOTS", "C-MEMBERS"}),
    )
