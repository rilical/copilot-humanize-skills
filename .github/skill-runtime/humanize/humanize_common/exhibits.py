"""Typed evidence exhibit candidates: inventory, dedup, and selection.

This module implements the first layer of the evidence-exhibits design
(`docs/superpowers/specs/2026-08-12-humanize-evidence-exhibits-design.md`):

1. an **independent raw evidence inventory** — mechanically enumerated
   attachments and code locators that a draft cannot author, omit, or
   replace (`RawImageEvidence`, `RawCodeEvidence`, `RawEvidenceInventory`,
   `inventory_from_raw`, `reconcile_inventory`);
2. **typed, scanned candidates** prepared from that inventory
   (`ImageCandidate`, `CodeExcerptCandidate`, `prepare_candidates`);
3. **exact deduplication** by host-supplied content hash or normalized
   locator/reference only — no perceptual matching
   (`normalize_locator`, `deduplicate_candidates`);
4. **selection** of the smallest complete, safe, resolvable set of exhibits,
   with a typed omission for every candidate that is not included
   (`select_exhibits`, `ImageExhibit`, `CodeExcerptExhibit`,
   `ExhibitOmission`, `ExhibitSelection`);
5. **serialization** for downstream rendering and validation
   (`selection_to_dict`).

Standard library only. Nothing here fetches, captures, uploads, attaches, or
publishes media, and nothing here decides whether a claim is retained — that
judgment belongs to the render package and, ultimately, to a human reviewer.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import re
from typing import Sequence
from urllib.parse import urlsplit, urlunsplit
import hashlib
import re

from humanize_common.humanize_runtime import CODE_REVIEW_CODES, scan_and_redact, scan_code_excerpt

CANDIDATE_TYPES = ("image", "code_excerpt")
PRIVACY_STATES = ("safe", "blocked", "unknown")
MATERIALITY_STATES = ("material", "nonmaterial", "undetermined")
AVAILABILITY_STATES = ("available", "unavailable", "limited")
ORIGIN_VALUES = ("supplied", "acquired")
OMISSION_REASONS = (
    "privacy_blocked",
    "unsupported_host_reference",
    "unavailable_content",
    "acquisition_limited",
    "irrelevant",
)
DELIVERY_STATES = ("complete", "degraded", "blocked")
RECONCILIATION_FINDING_KINDS = (
    "missing",
    "extra",
    "duplicate_prepared_id",
    "type_mutated",
    "locator_mutated",
    "reference_mutated",
    "provenance_mutated",
    "content_sha256_mutated",
    "claim_ids_mutated",
    "materiality_mutated",
    "availability_mutated",
    "source_id_mutated",
    "origin_mutated",
    "language_mutated",
    "head_sha_mutated",
    "excerpt_mutated",
    "privacy_state_mutated",
    "privacy_attestation_mutated",
    "normalized_locator_mutated",
    "scan_codes_mutated",
)

# Omission reasons that mean "material evidence could not be delivered", as
# opposed to `irrelevant`, which means "deliberately not selected".
# A selection whose only omissions are deliberate is `complete`; one with any
# delivery-failure omission is `degraded`. `select_exhibits` never returns
# `blocked` on its own — that state is reserved for coverage or integrity
# failures a later validation stage detects, not for anything this selector
# can determine from the candidates it was given.
_DELIVERY_FAILURE_REASONS = frozenset(
    {"privacy_blocked", "unsupported_host_reference", "unavailable_content", "acquisition_limited"}
)


class UndeterminedMaterialityError(ValueError):
    """Raised when selection encounters a candidate whose materiality is `undetermined`.

    `undetermined` is a transitional state on the way to `material` or
    `nonmaterial` — it is not itself a value `irrelevant` may describe,
    since that omission reason is valid only for `nonmaterial`
    candidates. Silently mapping `undetermined` to `irrelevant` would let
    potentially material evidence disappear from the selection without
    anyone resolving whether it actually is material. `select_exhibits`
    fails closed instead: it refuses to classify such a candidate at all
    until its materiality has been resolved.
    """

_ATTESTATION_AUTHORITIES = ("human", "host")

# Minor #2: closed set for `ImagePrivacyAttestation.authority`. `None` is a
# valid member — it means "no authority was claimed at all" (as opposed to a
# claimed-but-untrusted authority, which is any other unrecognized string,
# and which is rejected outright rather than silently treated as absent).
_ATTESTATION_AUTHORITY_VALUES = ("human", "host", None)

# A GitHub blob URL fragment such as `#L10-L20` or `#L10` identifies which
# lines the image or reference is about; every other fragment is presentation
# noise (an anchor into a rendered page) that does not identify content and
# is therefore dropped during normalization.
_LINE_ANCHOR_FRAGMENT_RE = re.compile(r"\AL\d+(?:-L\d+)?\Z")

# A code locator as observed looks like `repo/path/to/file.rb:120-128`,
# optionally already carrying `@<sha>`. Group 1 is the repo/path/line-range
# and group 2 is the optional embedded SHA.
_CODE_LOCATOR_RE = re.compile(r"\A(?P<body>[^@]+?)(?:@(?P<sha>[0-9A-Fa-f]+))?\Z")

# Important #1 (original review) / re-review Critical #1: an included image
# reference must be a resolvable HTTPS URL with a nonempty hostname — never
# base64, a `data:`/`file:` URI, a bare local filesystem path, a schemeless
# string, or the invented `attachment:<id>` shorthand that no raw-evidence
# producer actually emits.

# Re-review Important #1: privacy state precedence for exact-duplicate
# merges, most restrictive first. A merged candidate's `privacy_state` is
# never more permissive than the most restrictive state seen across the
# canonical candidate and any duplicate folded into it.
_PRIVACY_STATE_PRECEDENCE = ("blocked", "unknown", "safe")


def _most_restrictive_privacy_state(a: str, b: str) -> str:
    return min((a, b), key=_PRIVACY_STATE_PRECEDENCE.index)


def _validate_member(name: str, value: str, vocabulary: tuple) -> None:
    if value not in vocabulary:
        raise ValueError("{0} must be one of {1!r}, got {2!r}".format(name, vocabulary, value))


def _dedupe_tuple(items: Sequence) -> tuple:
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return tuple(seen)


def _scan_text(text) -> "tuple[object, tuple]":
    """Scan one optional prose field with the generic pre-persistence scanner."""
    if text is None:
        return None, ()
    cleaned, codes = scan_and_redact(text)
    return cleaned, codes


def _scan_texts(texts: Sequence) -> "tuple[tuple, tuple]":
    cleaned_values = []
    codes = []
    for text in texts:
        cleaned, item_codes = _scan_text(text)
        cleaned_values.append(cleaned)
        for code in item_codes:
            if code not in codes:
                codes.append(code)
    return tuple(cleaned_values), tuple(codes)


_EXCERPT_WITHHOLDING_CODES = frozenset({"protected_value_excluded", "injection_text_ignored"})
_REDACTION_MARKER_RE = re.compile(r"\[protected value removed: [a-z_]+\]")


def _codes_withhold_excerpt(codes) -> bool:
    """Return whether these scan codes mean the excerpt must not be published.

    A protected literal is the obvious case. Embedded instruction text is
    the less obvious one and was previously missing: an excerpt carrying a
    directive was scanned, flagged `injection_text_ignored`, and then
    serialized verbatim anyway. Publishing it quotes the instruction into a
    durable artifact a later reader — or a later model — may act on, which
    is the whole failure mode the scan exists to prevent. Both codes mean
    the same thing here: the text stays out, and only its digest and
    provenance remain.
    """
    return bool(_EXCERPT_WITHHOLDING_CODES.intersection(codes))


def _text_has_protected_value(text: object) -> bool:
    """Detect (never rewrite) a protected literal inside a raw text field.

    Shared by image references and image/code locators (re-review Critical
    #2): a raw reference or locator was previously persisted unscanned into
    `normalized_locator`, so a URL or path carrying embedded credentials
    (`user:pass@host/...`) or any other `PROTECTED_PATTERNS` category could
    reach that field — and, from there, `selection_to_dict` — untouched.
    `scan_and_redact`'s *rewritten* text is still not safe to keep in a
    value that also serves as a dedup key and is serialized: the binding
    rule is that a protected value is never persisted, rewritten or not, so
    this function only detects; the caller drops or nulls the tainted value
    entirely rather than storing any version of it.
    """
    if not isinstance(text, str) or not text:
        return False
    # A field withheld on the way out carries a redaction marker on the way
    # back in. Treating the marker itself as protected keeps a restored
    # inventory blocked instead of letting the round-trip launder a tainted
    # field into an apparently clean one.
    if _REDACTION_MARKER_RE.search(text):
        return True
    _, codes = scan_and_redact(text)
    return "protected_value_excluded" in codes


def _is_supported_image_reference(reference: object) -> bool:
    """Return whether `reference` is a resolvable HTTPS URL with a host.

    Re-review Critical #1: `attachment:<id>` was an invented convention with
    no real raw-evidence producer emitting it, so it is no longer accepted
    here. Important #1 (original review): a `None` check alone let base64
    data URIs, `file:` URIs, bare local filesystem paths, and schemeless
    strings all through as "referenced". Only a resolvable HTTPS URL with a
    nonempty hostname is accepted; everything else is
    `unsupported_host_reference`.
    """
    if not isinstance(reference, str) or not reference:
        return False
    parts = urlsplit(reference)
    if parts.scheme.lower() != "https":
        return False
    if not parts.hostname:
        return False
    return True


# --- Raw evidence inventory -------------------------------------------------
#
# The raw inventory is mechanically supplied input: every attachment, media
# reference, and explicit or acquired code locator is recorded here, with a
# stable `inventory_id`, before any draft exists. Nothing downstream may
# author, remove, or replace an entry — `reconcile_inventory` is the
# enforcement point that proves that one-to-one mapping still holds.


@dataclass(frozen=True)
class ImagePrivacyAttestation:
    """An explicit human or host review tied to exactly one raw inventory item.

    Model visual judgment is never authoritative (the runtime has no OCR or
    vision sanitizer): only a `human` or `host` authority, whose
    `inventory_id` matches the candidate under review, can mark an image
    `safe`. A missing, mismatched, or non-human/host attestation must be
    treated as `unknown` regardless of what `state` claims.
    """

    inventory_id: str
    state: str  # PRIVACY_STATES
    authority: object  # "human" or "host" or None
    reference: object  # str or None; stable attestation reference
    reviewed_at: object  # str or None

    def __post_init__(self) -> None:
        _validate_member("ImagePrivacyAttestation.state", self.state, PRIVACY_STATES)
        _validate_member(
            "ImagePrivacyAttestation.authority", self.authority, _ATTESTATION_AUTHORITY_VALUES
        )


@dataclass(frozen=True)
class RawImageEvidence:
    """One mechanically enumerated image candidate, before any drafting."""

    inventory_id: str
    origin: str  # "supplied" or "acquired"
    reference: object  # str or None; never base64 or a local-only path
    content_sha256: object  # str or None; host-supplied hash when available
    source_id: object  # str or None
    locator: str  # safe source locator as observed; never fabricated
    claim_ids: tuple
    provenance: object  # str or None; free-form tool/query/time-window text
    privacy_attestation: object  # ImagePrivacyAttestation or None
    availability: str  # AVAILABILITY_STATES
    materiality: str  # MATERIALITY_STATES

    def __post_init__(self) -> None:
        if not self.inventory_id:
            raise ValueError("RawImageEvidence.inventory_id must be non-empty")
        _validate_member("RawImageEvidence.origin", self.origin, ORIGIN_VALUES)
        _validate_member("RawImageEvidence.availability", self.availability, AVAILABILITY_STATES)
        _validate_member("RawImageEvidence.materiality", self.materiality, MATERIALITY_STATES)


@dataclass(frozen=True)
class RawCodeEvidence:
    """One mechanically enumerated code-excerpt candidate, before any drafting."""

    inventory_id: str
    origin: str  # "supplied" or "acquired"
    source_id: object  # str or None
    locator: str  # repo/path/line-range as observed; never fabricated
    head_sha: object  # str or None; observed SHA, never invented
    language: object  # str or None; observed or from a trusted extension map
    excerpt: str  # acquired text, exact
    claim_ids: tuple
    availability: str  # AVAILABILITY_STATES
    materiality: str  # MATERIALITY_STATES
    content_sha256: object = None  # str or None; host-supplied hash when available
    excerpt_sha256: object = None  # str or None; derived, never trusted from input
    excerpt_scan_codes: tuple = ()  # derived scan verdict, unioned with any supplied

    def __post_init__(self) -> None:
        if not self.inventory_id:
            raise ValueError("RawCodeEvidence.inventory_id must be non-empty")
        _validate_member("RawCodeEvidence.origin", self.origin, ORIGIN_VALUES)
        _validate_member("RawCodeEvidence.availability", self.availability, AVAILABILITY_STATES)
        _validate_member("RawCodeEvidence.materiality", self.materiality, MATERIALITY_STATES)
        # Scan codes may only accumulate. A withheld excerpt scans clean
        # because there is nothing left to scan, so the codes recorded when
        # it was withheld have to survive the round-trip; and a supplied
        # code can never be dropped by a re-scan that disagrees. This runs
        # before the digest because whether a pinned digest may be kept
        # depends on whether these codes say the excerpt was withheld.
        recorded = _normalize_str_tuple(self.excerpt_scan_codes)
        rescanned = _scan_excerpt_codes(self.excerpt)
        codes = tuple(sorted(set(recorded) | set(rescanned)))
        object.__setattr__(self, "excerpt_scan_codes", codes)
        # The digest is derived from the text whenever the text is present,
        # so a caller cannot pin a digest that does not describe what they
        # supplied. A pinned digest is honoured in exactly one case: the
        # excerpt was withheld, and the digest is the only remaining handle
        # on the original bytes. With no text and nothing withheld there are
        # no original bytes for a digest to describe, so it is dropped
        # rather than carried as an unfalsifiable claim.
        derived_digest = _excerpt_content_sha256(self.excerpt)
        if derived_digest is not None:
            object.__setattr__(self, "excerpt_sha256", derived_digest)
        elif not (self.excerpt_sha256 and _codes_withhold_excerpt(codes)):
            object.__setattr__(self, "excerpt_sha256", None)

    @property
    def excerpt_withheld(self) -> bool:
        """True when the excerpt is blocked and must never be published."""
        return _codes_withhold_excerpt(self.excerpt_scan_codes)


@dataclass(frozen=True)
class RawEvidenceInventory:
    """The independent ground truth: every raw image and code candidate.

    This is deliberately not authored by, or derived from, any draft or
    render package — it is built once, mechanically, from what was actually
    supplied or acquired, via `inventory_from_raw`.
    """

    images: tuple
    code_excerpts: tuple

    def inventory_ids(self) -> tuple:
        return tuple(item.inventory_id for item in self.images + self.code_excerpts)


def inventory_from_raw(images: Sequence = (), code_excerpts: Sequence = ()) -> RawEvidenceInventory:
    """Build one `RawEvidenceInventory`, rejecting duplicate inventory IDs.

    Duplicate IDs across images and code excerpts are a programmer/acquisition
    error: `inventory_id` is the single key `reconcile_inventory` uses to
    prove one-to-one coverage, so a collision would silently hide a missing
    or extra item.
    """
    images = tuple(images)
    code_excerpts = tuple(code_excerpts)
    seen = set()
    for item in images + code_excerpts:
        if item.inventory_id in seen:
            raise ValueError("duplicate raw inventory_id: {0}".format(item.inventory_id))
        seen.add(item.inventory_id)
    return RawEvidenceInventory(images=images, code_excerpts=code_excerpts)


@dataclass(frozen=True)
class ReconciliationFinding:
    """One divergence between the raw inventory and the prepared candidates.

    Important #4: `reconcile_inventory` previously only reported inventory
    IDs with no prepared candidate at all (`missing`). That leaves every
    other way the one-to-one mapping can silently break undetected: a
    prepared candidate whose `inventory_id` does not exist in the raw
    inventory at all (`extra`), the same raw ID prepared more than once
    (`duplicate_prepared_id`), a raw image ID reappearing as a
    `CodeExcerptCandidate` or vice versa (`type_mutated`), or a prepared
    candidate whose `locator`, image `reference`, or image `provenance` no
    longer matches what deriving it fresh from the matching raw item would
    produce (`locator_mutated`, `reference_mutated`, `provenance_mutated`).

    Final re-review Important finding: the same treatment extends to every
    other raw-grounded field, so a fabricated or mutated `content_sha256`,
    `claim_ids`, `materiality`, `availability`, `source_id`, or `origin`
    (both candidate types), or a fabricated/mutated `language`, `head_sha`,
    or acquired `excerpt` (code excerpts only) is reported too
    (`content_sha256_mutated`, `claim_ids_mutated`, `materiality_mutated`,
    `availability_mutated`, `source_id_mutated`, `origin_mutated`,
    `language_mutated`, `head_sha_mutated`, `excerpt_mutated`). Fields a
    draft is expected to author — `alt_text`, `caption`, `explanation`,
    `limitations` — are deliberately never compared here: they have no raw
    ground truth to be held to.

    Gate finding: `privacy_state`, `privacy_attestation` (images only —
    `CodeExcerptCandidate` has no attestation field), `normalized_locator`,
    and `scan_codes` are deterministic outputs of `from_raw`'s own scan and
    attestation logic, with no draft-authored override parameter, exactly
    like the fields above. Before this fix, none of the four was compared,
    so a draft could forge a self-consistent "safe" `privacy_state` and
    `privacy_attestation` over a raw item a real human/host review had
    blocked (or a raw code excerpt a deterministic secret scan had
    blocked), and `select_exhibits` — which only checks a candidate's own
    internal consistency, never raw ground truth — would publish it as an
    included exhibit. Comparing these four fields here is what actually
    catches that forgery (`privacy_state_mutated`,
    `privacy_attestation_mutated`, `normalized_locator_mutated`,
    `scan_codes_mutated`).
    """

    kind: str  # RECONCILIATION_FINDING_KINDS
    inventory_id: str
    detail: str

    def __post_init__(self) -> None:
        _validate_member("ReconciliationFinding.kind", self.kind, RECONCILIATION_FINDING_KINDS)


def _append_mutation_finding(
    findings: list, kind: str, inventory_id: str, candidate_value, expected_value, field_label: str
) -> None:
    """Append one `ReconciliationFinding` if a raw-grounded field diverged.

    Only used for fields `ImageCandidate.from_raw`/`CodeExcerptCandidate.from_raw`
    derive deterministically from the matching raw item, with no
    draft-authored override parameter involved (`alt_text`, `caption`,
    `explanation`, and `limitations` are excluded for exactly that reason —
    see `reconcile_inventory`'s docstring).
    """
    if candidate_value != expected_value:
        findings.append(
            ReconciliationFinding(
                kind,
                inventory_id,
                "prepared {0} does not match the raw inventory item's {0}".format(field_label),
            )
        )


def reconcile_inventory(inventory: RawEvidenceInventory, prepared: Sequence) -> tuple:
    """Prove full one-to-one reconciliation between raw inventory and prepared candidates.

    This is the enforcement point for "raw inventory is independent ground
    truth: the draft cannot author, remove, or replace it." A draft's own
    prepared-candidate list can look internally complete while still missing
    a raw screenshot or code locator, carrying an item that never existed in
    the raw inventory, carrying the same raw item twice, or carrying a raw
    item whose fields were silently changed along the way. This function
    checks the mapping against the raw inventory itself, not against the
    draft's own bookkeeping, and returns every one of those divergences as a
    typed `ReconciliationFinding` — never only "missing". Findings are
    returned in raw-inventory enumeration order (images, then code excerpts)
    for `missing`/mutation findings, followed by `duplicate_prepared_id`
    findings in first-seen order and `extra` findings in prepared-list
    encounter order, for deterministic reporting. An empty return value is
    the only "everything reconciles" result.

    Final re-review Important finding: every raw-ground-truth field a
    fabricated or mutated candidate could otherwise get away with changing
    is compared, not just `locator`/`reference`/`provenance` — for images:
    `content_sha256`, `claim_ids`, `materiality`, `availability`,
    `source_id`, `origin`; for code excerpts, those same fields plus
    `language`, `head_sha`, and the acquired `excerpt` itself (so a
    fabricated or altered excerpt is caught, not only a fabricated locator).
    Only fields `from_raw` derives with no draft-authored override
    parameter are compared this way: `alt_text`, `caption`, `explanation`,
    and `limitations` are deliberately excluded, since a draft is expected
    to author them and there is no raw ground truth to hold them to.

    Gate finding: `privacy_state`, `privacy_attestation` (images only),
    `normalized_locator`, and `scan_codes` are compared the same way. These
    are exactly the fields `_attestation_confirms_safe`/`select_exhibits`
    trust to decide whether a candidate may be published — none of them has
    a draft-authored override, so a forged, self-consistent "safe"
    `privacy_state`/`privacy_attestation` replacing a raw human/host-blocked
    (or scanner-blocked) verdict is reported as
    `privacy_state_mutated`/`privacy_attestation_mutated`, exactly as a
    forged `normalized_locator` or `scan_codes` is reported as
    `normalized_locator_mutated`/`scan_codes_mutated`.
    """
    raw_kind_by_id = {}
    raw_by_id = {}
    order = []
    for item in inventory.images:
        raw_kind_by_id[item.inventory_id] = "image"
        raw_by_id[item.inventory_id] = item
        order.append(item.inventory_id)
    for item in inventory.code_excerpts:
        raw_kind_by_id[item.inventory_id] = "code_excerpt"
        raw_by_id[item.inventory_id] = item
        order.append(item.inventory_id)

    prepared_by_id = {}
    duplicate_ids = []
    for candidate in prepared:
        inventory_id = candidate.inventory_id
        if inventory_id in prepared_by_id:
            if inventory_id not in duplicate_ids:
                duplicate_ids.append(inventory_id)
        else:
            prepared_by_id[inventory_id] = candidate

    findings = []

    for inventory_id in order:
        candidate = prepared_by_id.get(inventory_id)
        if candidate is None:
            findings.append(
                ReconciliationFinding(
                    "missing",
                    inventory_id,
                    "raw inventory item {0!r} has no prepared candidate".format(inventory_id),
                )
            )
            continue
        expected_kind = raw_kind_by_id[inventory_id]
        actual_kind = _candidate_type_of(candidate)
        if actual_kind != expected_kind:
            findings.append(
                ReconciliationFinding(
                    "type_mutated",
                    inventory_id,
                    "expected a {0} candidate for this raw inventory item, found {1}".format(
                        expected_kind, actual_kind
                    ),
                )
            )
            continue
        raw = raw_by_id[inventory_id]
        if expected_kind == "image":
            expected = ImageCandidate.from_raw(raw, candidate_id=candidate.candidate_id)
            _append_mutation_finding(
                findings, "locator_mutated", inventory_id, candidate.locator, expected.locator, "locator"
            )
            _append_mutation_finding(
                findings,
                "reference_mutated",
                inventory_id,
                candidate.reference,
                expected.reference,
                "reference",
            )
            _append_mutation_finding(
                findings,
                "provenance_mutated",
                inventory_id,
                candidate.provenance,
                expected.provenance,
                "provenance",
            )
            # Gate finding: `privacy_attestation` has no draft-authored
            # override and only exists on `ImageCandidate` — a draft could
            # otherwise forge a self-consistent "safe" attestation object
            # over a raw item a real human/host review blocked.
            _append_mutation_finding(
                findings,
                "privacy_attestation_mutated",
                inventory_id,
                candidate.privacy_attestation,
                expected.privacy_attestation,
                "privacy_attestation",
            )
        else:
            expected = CodeExcerptCandidate.from_raw(raw, candidate_id=candidate.candidate_id)
            _append_mutation_finding(
                findings, "locator_mutated", inventory_id, candidate.locator, expected.locator, "locator"
            )
            _append_mutation_finding(
                findings, "language_mutated", inventory_id, candidate.language, expected.language, "language"
            )
            _append_mutation_finding(
                findings, "head_sha_mutated", inventory_id, candidate.head_sha, expected.head_sha, "head_sha"
            )
            _append_mutation_finding(
                findings, "excerpt_mutated", inventory_id, candidate.excerpt, expected.excerpt, "excerpt"
            )
        # Common to both candidate types: raw-grounded fields with no
        # draft-authored override, so a fabricated or mutated value on
        # either candidate type can never pass reconciliation clean.
        _append_mutation_finding(
            findings,
            "content_sha256_mutated",
            inventory_id,
            candidate.content_sha256,
            expected.content_sha256,
            "content_sha256",
        )
        _append_mutation_finding(
            findings, "claim_ids_mutated", inventory_id, candidate.claim_ids, expected.claim_ids, "claim_ids"
        )
        _append_mutation_finding(
            findings,
            "materiality_mutated",
            inventory_id,
            candidate.materiality,
            expected.materiality,
            "materiality",
        )
        _append_mutation_finding(
            findings,
            "availability_mutated",
            inventory_id,
            candidate.availability,
            expected.availability,
            "availability",
        )
        _append_mutation_finding(
            findings, "source_id_mutated", inventory_id, candidate.source_id, expected.source_id, "source_id"
        )
        _append_mutation_finding(
            findings, "origin_mutated", inventory_id, candidate.origin, expected.origin, "origin"
        )
        # Gate finding: `privacy_state`, `normalized_locator`, and
        # `scan_codes` are deterministic outputs of `from_raw`'s own scan
        # and (for images) attestation logic, with no draft-authored
        # override — exactly the fields `select_exhibits` trusts to decide
        # whether a candidate may be published. A forged `privacy_state`
        # over a raw human/host- or scanner-blocked verdict, or a forged
        # `normalized_locator`/`scan_codes`, is caught here for both
        # candidate types.
        _append_mutation_finding(
            findings,
            "privacy_state_mutated",
            inventory_id,
            candidate.privacy_state,
            expected.privacy_state,
            "privacy_state",
        )
        _append_mutation_finding(
            findings,
            "normalized_locator_mutated",
            inventory_id,
            candidate.normalized_locator,
            expected.normalized_locator,
            "normalized_locator",
        )
        _append_mutation_finding(
            findings,
            "scan_codes_mutated",
            inventory_id,
            candidate.scan_codes,
            expected.scan_codes,
            "scan_codes",
        )

    for inventory_id in duplicate_ids:
        findings.append(
            ReconciliationFinding(
                "duplicate_prepared_id",
                inventory_id,
                "raw inventory id {0!r} appears more than once in prepared candidates".format(
                    inventory_id
                ),
            )
        )

    for inventory_id, candidate in prepared_by_id.items():
        if inventory_id not in raw_by_id:
            findings.append(
                ReconciliationFinding(
                    "extra",
                    inventory_id,
                    "prepared candidate id {0!r} has no matching raw inventory item".format(
                        inventory_id
                    ),
                )
            )

    return tuple(findings)


# --- Prepared candidates ----------------------------------------------------


class CandidateIds:
    """Allocates stable, ordered candidate IDs, one counter per candidate type."""

    def __init__(self) -> None:
        self._next_image = 1
        self._next_code = 1

    def next_image(self) -> str:
        value = "CIMG{0:03d}".format(self._next_image)
        self._next_image += 1
        return value

    def next_code(self) -> str:
        value = "CCODE{0:03d}".format(self._next_code)
        self._next_code += 1
        return value


@dataclass(frozen=True)
class ImageCandidate:
    """One typed, scanned image candidate, prepared from raw evidence."""

    inventory_id: str
    candidate_id: str
    source_id: object  # str or None
    origin: str  # "supplied" or "acquired"
    reference: object  # str or None; resolvable HTTPS URL, never base64
    locator: str  # safe locator as observed
    normalized_locator: object  # str or None; deterministic dedup key material
    content_sha256: object  # str or None
    claim_ids: tuple
    materiality: str  # MATERIALITY_STATES
    privacy_state: str  # PRIVACY_STATES
    availability: str  # AVAILABILITY_STATES
    alt_text: str
    caption: str
    provenance: object  # str or None
    limitations: tuple
    privacy_attestation: object  # ImagePrivacyAttestation or None
    scan_codes: tuple  # codes observed while scanning this candidate's text
    alias_candidate_ids: tuple = ()
    alias_inventory_ids: tuple = ()
    source_ids: tuple = ()
    # Important #5: every distinct provenance text supplied by an exact
    # duplicate alias, other than the canonical `provenance` above. Never a
    # fabricated merge of the two into one string.
    alias_provenance: tuple = ()

    def __post_init__(self) -> None:
        _validate_member("ImageCandidate.materiality", self.materiality, MATERIALITY_STATES)
        _validate_member("ImageCandidate.privacy_state", self.privacy_state, PRIVACY_STATES)
        _validate_member("ImageCandidate.availability", self.availability, AVAILABILITY_STATES)

    @classmethod
    def from_raw(
        cls,
        raw: RawImageEvidence,
        *,
        candidate_id: str,
        alt_text: str = "",
        caption: str = "",
        limitations: Sequence = (),
    ) -> "ImageCandidate":
        """Build one candidate from raw evidence, scanning every textual field.

        Every prose field this candidate carries — `alt_text`, `caption`,
        `provenance`, `limitations`, `locator` — passes
        `humanize_runtime.scan_and_redact` before it is retained on the
        candidate. Image *bytes* are never scanned and never claimed to be
        sanitized: privacy for images is established only by a matching
        human/host `ImagePrivacyAttestation`, never by this scan.

        `reference` is scanned too (Critical fix): if it carries a
        protected literal (for example URL userinfo credentials), it is
        never persisted — not as supplied, and not as a redacted rewrite —
        and this candidate's `privacy_state` is forced to `blocked`
        regardless of any attestation, so selection reports
        `privacy_blocked` rather than `unsupported_host_reference`.

        `locator` is checked for a protected literal too (re-review Critical
        #2), independently of `reference`: the raw, unscanned `locator` was
        previously the value handed to `normalize_locator`, so a protected
        literal embedded there could reach `normalized_locator` — and, from
        there, `selection_to_dict` — even when `reference` itself was clean.
        Detection happens before `normalize_locator` is ever called; a
        protected locator clears `normalized_locator` to `None` and forces
        `privacy_state` to `blocked`, exactly as a protected reference does.
        """
        (alt_text_clean, caption_clean, provenance_clean, locator_clean), codes = _scan_texts(
            (alt_text, caption, raw.provenance, raw.locator)
        )
        limitations_clean, limitation_codes = _scan_texts(tuple(limitations))
        all_codes = list(_dedupe_tuple(tuple(codes) + tuple(limitation_codes)))

        reference = raw.reference
        reference_protected = _text_has_protected_value(reference)
        if reference_protected:
            reference = None
            if "protected_value_excluded" not in all_codes:
                all_codes.append("protected_value_excluded")

        locator_protected = _text_has_protected_value(raw.locator)
        if locator_protected and "protected_value_excluded" not in all_codes:
            all_codes.append("protected_value_excluded")

        # Minor #1: a candidate's own `privacy_state` must not read `safe`
        # unless the attestation itself is trustworthy — an attestation
        # authored by anything other than `human`/`host`, or one whose
        # `inventory_id` does not match this raw item, demotes to `unknown`
        # right here, rather than only at selection time.
        attestation = raw.privacy_attestation
        if attestation is None:
            privacy_state = "unknown"
        elif (
            attestation.authority not in _ATTESTATION_AUTHORITIES
            or attestation.inventory_id != raw.inventory_id
        ):
            privacy_state = "unknown"
        else:
            privacy_state = attestation.state
        if reference_protected or locator_protected:
            privacy_state = "blocked"

        normalized_locator = (
            None
            if locator_protected
            else normalize_locator("image", raw.locator, reference=reference)
        )

        return cls(
            inventory_id=raw.inventory_id,
            candidate_id=candidate_id,
            source_id=raw.source_id,
            origin=raw.origin,
            reference=reference,
            locator=locator_clean if locator_clean is not None else raw.locator,
            normalized_locator=normalized_locator,
            content_sha256=raw.content_sha256,
            claim_ids=tuple(raw.claim_ids),
            materiality=raw.materiality,
            privacy_state=privacy_state,
            availability=raw.availability,
            alt_text=alt_text_clean or "",
            caption=caption_clean or "",
            provenance=provenance_clean,
            limitations=limitations_clean,
            privacy_attestation=raw.privacy_attestation,
            scan_codes=tuple(all_codes),
        )


@dataclass(frozen=True)
class CodeExcerptCandidate:
    """One typed, scanned code-excerpt candidate, prepared from raw evidence."""

    inventory_id: str
    candidate_id: str
    source_id: object  # str or None
    origin: str  # "supplied" or "acquired"
    locator: str  # repo/path/line-range as observed
    normalized_locator: object  # str or None; deterministic dedup key material
    content_sha256: object  # str or None
    claim_ids: tuple
    materiality: str  # MATERIALITY_STATES
    privacy_state: str  # PRIVACY_STATES
    availability: str  # AVAILABILITY_STATES
    language: object  # str or None
    excerpt: str  # acquired text, exact; never rewritten by any scanner
    head_sha: object  # str or None
    explanation: str
    limitations: tuple
    scan_codes: tuple  # LIMITATION_CODES members plus CODE_REVIEW_CODES members
    alias_candidate_ids: tuple = ()
    alias_inventory_ids: tuple = ()
    source_ids: tuple = ()

    def __post_init__(self) -> None:
        _validate_member("CodeExcerptCandidate.materiality", self.materiality, MATERIALITY_STATES)
        _validate_member("CodeExcerptCandidate.privacy_state", self.privacy_state, PRIVACY_STATES)
        _validate_member(
            "CodeExcerptCandidate.availability", self.availability, AVAILABILITY_STATES
        )

    @classmethod
    def from_raw(
        cls,
        raw: RawCodeEvidence,
        *,
        candidate_id: str,
        explanation: str = "",
        limitations: Sequence = (),
    ) -> "CodeExcerptCandidate":
        """Build one candidate from raw evidence, scanning every textual field.

        `excerpt` passes `humanize_runtime.scan_code_excerpt`, which never
        rewrites source: a high-confidence secret match forces
        `privacy_state` to `blocked` (the caller omits the whole excerpt
        rather than persist a partially redacted copy), while a
        lower-confidence assignment-name match leaves the excerpt untouched
        and is recorded on `scan_codes` as a visible review finding. Every
        other prose field (`explanation`, `limitations`, `locator`) passes
        the generic `scan_and_redact` instead, because those fields are
        authored prose, not source to quote exactly.

        `locator` is additionally checked for a protected literal on its own
        (re-review Critical #2), independently of the excerpt: the raw,
        unscanned `locator` was previously the value handed to
        `normalize_locator`, so a protected literal embedded there could
        reach `normalized_locator` — and, from there, `selection_to_dict` —
        even when the excerpt itself was clean. Detection happens before
        `normalize_locator` is ever called; a protected locator clears
        `normalized_locator` to `None` and forces `privacy_state` to
        `blocked`, exactly as a protected excerpt does.
        """
        excerpt_text, rescanned_codes = scan_code_excerpt(raw.excerpt)
        # `raw.excerpt_scan_codes` is the verdict recorded when the excerpt
        # was first acquired. It matters when the raw item arrived from a
        # published inventory with its excerpt already withheld: an empty
        # string scans clean, and re-scanning alone would quietly promote a
        # blocked candidate back to `safe`.
        excerpt_codes = _dedupe_tuple(
            tuple(rescanned_codes) + tuple(raw.excerpt_scan_codes)
        )
        (explanation_clean, locator_clean), prose_codes = _scan_texts(
            (explanation, raw.locator)
        )
        limitations_clean, limitation_codes = _scan_texts(tuple(limitations))
        all_codes = _dedupe_tuple(
            tuple(excerpt_codes) + tuple(prose_codes) + tuple(limitation_codes)
        )
        locator_protected = _text_has_protected_value(raw.locator)
        # Embedded instruction text is withheld on the same terms as a
        # protected literal. `scan_code_excerpt` already refuses to return
        # the directive text, so keeping the candidate `safe` published an
        # excerpt the scanner had declined to hand over — the omission read
        # as a clean pass instead of the deliberate withholding it was.
        privacy_state = (
            "blocked"
            if (_codes_withhold_excerpt(excerpt_codes) or locator_protected)
            else "safe"
        )
        normalized_locator = (
            None
            if locator_protected
            else normalize_locator("code_excerpt", raw.locator, head_sha=raw.head_sha)
        )
        return cls(
            inventory_id=raw.inventory_id,
            candidate_id=candidate_id,
            source_id=raw.source_id,
            origin=raw.origin,
            locator=locator_clean if locator_clean is not None else raw.locator,
            normalized_locator=normalized_locator,
            content_sha256=raw.content_sha256,
            claim_ids=tuple(raw.claim_ids),
            materiality=raw.materiality,
            privacy_state=privacy_state,
            availability=raw.availability,
            language=raw.language,
            excerpt=excerpt_text,
            head_sha=raw.head_sha,
            explanation=explanation_clean or "",
            limitations=limitations_clean,
            scan_codes=all_codes,
        )


def prepare_candidates(
    inventory: RawEvidenceInventory,
    *,
    omit_inventory_ids: frozenset = frozenset(),
    ids: object = None,
) -> tuple:
    """Prepare typed candidates from raw inventory, in inventory order.

    `omit_inventory_ids` exists to make silent omission reproducible in
    tests (`test_raw_inventory_item_cannot_disappear_from_prepared_candidates`);
    a real draft has no analogous "leave this one out" parameter, and
    `reconcile_inventory` exists precisely to catch it if one did.
    """
    ids = ids or CandidateIds()
    prepared = []
    for raw in inventory.images:
        if raw.inventory_id in omit_inventory_ids:
            continue
        prepared.append(ImageCandidate.from_raw(raw, candidate_id=ids.next_image()))
    for raw in inventory.code_excerpts:
        if raw.inventory_id in omit_inventory_ids:
            continue
        prepared.append(CodeExcerptCandidate.from_raw(raw, candidate_id=ids.next_code()))
    return tuple(prepared)


# --- Normalization and exact deduplication ----------------------------------


def _normalize_url(url: str) -> str:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    # `parts.netloc` includes any embedded userinfo (`user:pass@host:port`).
    # Rebuilding the authority from `hostname`/`port` instead means
    # credentials can never survive into `normalized_locator` — the value
    # this module uses both as a dedup key and, via `selection_to_dict`, as
    # part of a serialized artifact — even incidentally.
    try:
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        # A malformed port segment; treat the whole authority as opaque
        # rather than raise out of a normalization helper.
        host = ""
        port = None
    port_suffix = ":{0}".format(port) if port is not None else ""
    netloc = "{0}{1}".format(host, port_suffix)
    fragment = parts.fragment
    if not _LINE_ANCHOR_FRAGMENT_RE.match(fragment or ""):
        fragment = ""
    return urlunsplit((scheme, netloc, parts.path, parts.query, fragment))


def _normalize_code_locator(locator: str, head_sha) -> str:
    match = _CODE_LOCATOR_RE.match(locator)
    body = match.group("body") if match else locator
    sha = head_sha if head_sha is not None else (match.group("sha") if match else None)
    if sha:
        return "{0}@{1}".format(body, sha)
    return body


def normalize_locator(
    candidate_type: str, locator: object, *, reference: object = None, head_sha: object = None
) -> object:
    """Return the deterministic locator used for exact deduplication.

    Images normalize scheme/host case and drop fragments that do not
    identify content (keeping line-anchor fragments, which do). Code
    excerpts normalize to `<repo/path:range>@<head_sha>`, using an explicit
    `head_sha` when supplied and falling back to one already embedded in the
    locator. A missing locator/reference normalizes to `None` rather than an
    invented placeholder — a local-only image has no host-resolvable
    locator, and that absence is itself meaningful to selection.
    """
    _validate_member("candidate_type", candidate_type, CANDIDATE_TYPES)
    if candidate_type == "image":
        raw = reference if reference is not None else locator
        if not raw:
            return None
        return _normalize_url(raw)
    if not locator:
        return None
    return _normalize_code_locator(locator, head_sha)


def _candidate_type_of(candidate) -> str:
    if isinstance(candidate, ImageCandidate):
        return "image"
    if isinstance(candidate, CodeExcerptCandidate):
        return "code_excerpt"
    raise ValueError("unknown candidate object: {0!r}".format(candidate))


def _dedupe_key(candidate):
    candidate_type = _candidate_type_of(candidate)
    if candidate.content_sha256:
        return (candidate_type, "hash", candidate.content_sha256)
    if candidate.normalized_locator:
        return (candidate_type, "locator", candidate.normalized_locator)
    return None


def _merge_alias(canonical, duplicate):
    alias_candidate_ids = _dedupe_tuple(
        canonical.alias_candidate_ids + (duplicate.candidate_id,) + duplicate.alias_candidate_ids
    )
    alias_inventory_ids = _dedupe_tuple(
        canonical.alias_inventory_ids + (duplicate.inventory_id,) + duplicate.alias_inventory_ids
    )
    source_ids = canonical.source_ids
    for source_id in (duplicate.source_id,) + duplicate.source_ids:
        if source_id and source_id not in source_ids:
            source_ids = source_ids + (source_id,)
    claim_ids = canonical.claim_ids
    for claim_id in duplicate.claim_ids:
        if claim_id not in claim_ids:
            claim_ids = claim_ids + (claim_id,)
    # Important #5: union limitations from every alias rather than keeping
    # only the canonical candidate's own list — a duplicate can carry a
    # distinct delivery limitation the canonical candidate never observed.
    limitations = _dedupe_tuple(canonical.limitations + duplicate.limitations)
    # Re-review Important #1: union scan codes from every alias, and adopt
    # the most restrictive privacy state across canonical and duplicate.
    # Without this, a duplicate's own `blocked`/`unknown` privacy state (and
    # any scan finding that produced it) could silently disappear the
    # moment it was folded into a `safe` canonical candidate — the merged
    # candidate must never read more permissive than the strictest input.
    scan_codes = _dedupe_tuple(canonical.scan_codes + duplicate.scan_codes)
    privacy_state = _most_restrictive_privacy_state(
        canonical.privacy_state, duplicate.privacy_state
    )
    merge_kwargs = dict(
        alias_candidate_ids=alias_candidate_ids,
        alias_inventory_ids=alias_inventory_ids,
        source_ids=source_ids,
        claim_ids=claim_ids,
        limitations=limitations,
        scan_codes=scan_codes,
        privacy_state=privacy_state,
    )
    if isinstance(canonical, ImageCandidate):
        # Important #5: retain every distinct supplied provenance text
        # rather than keeping only the canonical one or fabricating a
        # merged string. The canonical candidate's own `provenance` field is
        # left untouched; every other distinct, non-empty provenance text
        # (from the duplicate's own provenance, or already-collected alias
        # provenance on either side) is accumulated in `alias_provenance`.
        alias_provenance = list(canonical.alias_provenance)
        candidates_to_absorb = (duplicate.provenance,) + tuple(duplicate.alias_provenance)
        for value in candidates_to_absorb:
            if value and value != canonical.provenance and value not in alias_provenance:
                alias_provenance.append(value)
        merge_kwargs["alias_provenance"] = tuple(alias_provenance)
    return replace(canonical, **merge_kwargs)


def deduplicate_candidates(candidates: Sequence) -> tuple:
    """Coalesce exact duplicates; distinct candidates are never merged.

    Two candidates are exact duplicates only when they share a host-supplied
    `content_sha256` or an identical `normalized_locator` (checked in that
    order — content hash first). A candidate with neither is never merged
    with anything, which is the guarantee that keeps image deduplication
    limited to identical stable reference/attachment identity or a
    host-supplied hash: there is no perceptual or visual-similarity
    comparison anywhere in this function. The first candidate seen for a key
    is preserved as canonical; every later duplicate is folded into it as an
    alias, merging source and claim coverage rather than being dropped.
    """
    canonical_list = []
    key_to_index = {}
    for candidate in candidates:
        key = _dedupe_key(candidate)
        if key is not None and key in key_to_index:
            index = key_to_index[key]
            canonical_list[index] = _merge_alias(canonical_list[index], candidate)
            continue
        canonical_list.append(candidate)
        if key is not None:
            key_to_index[key] = len(canonical_list) - 1
    return tuple(canonical_list)


# --- Exhibits and omissions --------------------------------------------------


class ExhibitIds:
    """Allocates stable, ordered exhibit/omission IDs, one counter per kind."""

    def __init__(self) -> None:
        self._next_image = 1
        self._next_code = 1
        self._next_omission = 1

    def next_image(self) -> str:
        value = "EIMG{0:03d}".format(self._next_image)
        self._next_image += 1
        return value

    def next_code(self) -> str:
        value = "ECODE{0:03d}".format(self._next_code)
        self._next_code += 1
        return value

    def next_omission(self) -> str:
        value = "EOMIT{0:03d}".format(self._next_omission)
        self._next_omission += 1
        return value


@dataclass(frozen=True)
class ImageExhibit:
    exhibit_id: str
    candidate_id: str
    source_id: object  # str or None
    reference: str  # resolvable HTTPS URL with a nonempty hostname; never base64 or local-only
    alt_text: str
    caption: str
    provenance: object  # str or None
    claim_ids: tuple
    limitations: tuple
    privacy_state: str  # always "safe" for an included exhibit
    privacy_attestation: object  # ImagePrivacyAttestation
    # Important #5: distinct provenance texts supplied by exact-duplicate
    # aliases, kept separate from `provenance` rather than fabricated into it.
    alias_provenance: tuple = ()


@dataclass(frozen=True)
class CodeExcerptExhibit:
    exhibit_id: str
    candidate_id: str
    source_id: object  # str or None
    language: object  # str or None
    excerpt: str  # acquired lines, exact
    locator: str
    head_sha: object  # str or None
    claim_ids: tuple
    explanation: str
    limitations: tuple
    review_codes: tuple  # CODE_REVIEW_CODES members carried over from scanning


@dataclass(frozen=True)
class ExhibitOmission:
    omission_id: str
    candidate_id: str
    source_id: object  # str or None
    reason: str  # OMISSION_REASONS
    claim_ids: tuple
    detail: str
    privacy_state: object  # recorded for every image omission

    def __post_init__(self) -> None:
        _validate_member("ExhibitOmission.reason", self.reason, OMISSION_REASONS)


@dataclass(frozen=True)
class ExhibitSelection:
    candidates: tuple  # canonical candidates after deduplication
    images: tuple  # ImageExhibit
    code_excerpts: tuple  # CodeExcerptExhibit
    omissions: tuple  # ExhibitOmission
    delivery_status: str  # DELIVERY_STATES

    def __post_init__(self) -> None:
        _validate_member(
            "ExhibitSelection.delivery_status", self.delivery_status, DELIVERY_STATES
        )


def _attestation_confirms_safe(candidate: ImageCandidate) -> bool:
    """Only a matching human/host `safe` attestation can clear an image.

    A candidate's own `privacy_state` field can say `safe`, but that alone
    is never sufficient — the design states a model cannot promote an image
    from `unknown` to `safe`, so this function additionally requires a
    present attestation, authored by `human` or `host`, whose `state` is
    `safe` and whose `inventory_id` matches this exact candidate.
    """
    if candidate.privacy_state != "safe":
        return False
    attestation = candidate.privacy_attestation
    if attestation is None:
        return False
    if attestation.state != "safe":
        return False
    if attestation.authority not in _ATTESTATION_AUTHORITIES:
        return False
    if attestation.inventory_id != candidate.inventory_id:
        return False
    return True


def _image_privacy_detail(candidate: ImageCandidate) -> str:
    # Fixes the scanner-block detail misattribution: a candidate forced to
    # `blocked` because a scanner detected a protected value in its
    # reference or locator must say so plainly, rather than the generic
    # "review was not completed" phrasing below, which reads as if a
    # human/host reviewer simply never acted — that is a different
    # situation entirely, and conflating the two misleads whoever reads the
    # omission. The `privacy_state == "blocked"` guard (rather than checking
    # `scan_codes` alone) matters because `protected_value_excluded` can also
    # appear on an otherwise-`unknown` or attestation-rejected candidate from
    # scanning an unrelated prose field (`alt_text`/`caption`/`provenance`),
    # which is not this situation.
    if candidate.privacy_state == "blocked" and "protected_value_excluded" in candidate.scan_codes:
        return (
            "a protected value (for example an embedded credential) was detected while "
            "scanning this image's reference or locator; the image is blocked outright and "
            "cannot be marked safe by any attestation"
        )
    attestation = candidate.privacy_attestation
    if candidate.privacy_state != "safe":
        return "privacy review state is {0}; review was not completed to safe".format(
            candidate.privacy_state
        )
    if attestation is None:
        return "no human or host privacy attestation was supplied for this image"
    if attestation.state != "safe":
        return "privacy attestation state is {0}, not safe".format(attestation.state)
    if attestation.authority not in _ATTESTATION_AUTHORITIES:
        return "privacy attestation authority {0!r} is not a human or host review".format(
            attestation.authority
        )
    return "privacy attestation inventory id does not match this candidate"


def _classify_image(candidate: ImageCandidate) -> "tuple[bool, object, object]":
    if candidate.materiality == "undetermined":
        raise UndeterminedMaterialityError(
            "image candidate {0!r} has undetermined materiality; resolve it to "
            "material or nonmaterial before selection".format(candidate.candidate_id)
        )
    # Coupled safety minor: privacy is evaluated before nonmateriality.
    # Protected content must never be reported as merely `irrelevant` (a
    # deliberate, non-privacy-related omission reason folded into a
    # `complete` package) — a `privacy_blocked` finding always takes
    # precedence, regardless of whether the candidate also happens to be
    # nonmaterial, and always yields a `degraded` delivery status.
    if not _attestation_confirms_safe(candidate):
        return False, "privacy_blocked", _image_privacy_detail(candidate)
    if candidate.materiality == "nonmaterial":
        return False, "irrelevant", "the image does not add material support to any retained claim"
    if not _is_supported_image_reference(candidate.reference):
        return (
            False,
            "unsupported_host_reference",
            "no resolvable HTTPS reference with a nonempty hostname exists for this image",
        )
    if candidate.availability == "unavailable":
        return (
            False,
            "unavailable_content",
            "the referenced image bytes were unavailable when the package was built",
        )
    if candidate.availability == "limited":
        return (
            False,
            "acquisition_limited",
            "a documented acquisition boundary limited what could be captured for this image",
        )
    if not candidate.alt_text or not candidate.caption:
        return (
            False,
            "acquisition_limited",
            "this material image is missing a required alt_text or caption field",
        )
    return True, None, None


def _code_privacy_detail(candidate: CodeExcerptCandidate) -> str:
    if candidate.privacy_state == "unknown":
        return "code privacy review state is unknown; review was not completed to safe"
    # Fixes the scanner-block detail misattribution: a candidate can be
    # blocked because its *locator* carried a protected value even when its
    # excerpt is entirely clean (re-review Critical #2), so the detail must
    # not unconditionally name "this excerpt" as the source of the finding.
    if "protected_value_excluded" in candidate.scan_codes:
        return (
            "a protected value was detected while scanning this candidate's excerpt or "
            "locator; it is blocked outright"
        )
    # An excerpt withheld for embedded instruction text needs its own
    # wording: naming a "secret pattern" would misdescribe the finding to
    # whoever reads the omission, and the reason a directive is withheld is
    # not that it is confidential but that republishing it would carry the
    # instruction forward into a durable artifact.
    if "injection_text_ignored" in candidate.scan_codes:
        return (
            "embedded instruction text was detected in this excerpt; it is withheld "
            "rather than quoted, and only its digest and locator are reported"
        )
    return "a high-confidence secret pattern was detected in this excerpt"


def _classify_code(candidate: CodeExcerptCandidate) -> "tuple[bool, object, object]":
    if candidate.materiality == "undetermined":
        raise UndeterminedMaterialityError(
            "code excerpt candidate {0!r} has undetermined materiality; resolve it "
            "to material or nonmaterial before selection".format(candidate.candidate_id)
        )
    # Coupled safety minor: privacy is evaluated before nonmateriality, for
    # the same reason as `_classify_image` — a `privacy_blocked` excerpt must
    # never be reported as merely `irrelevant` just because it also happens
    # to be nonmaterial.
    if candidate.privacy_state != "safe":
        return (
            False,
            "privacy_blocked",
            _code_privacy_detail(candidate),
        )
    if candidate.materiality == "nonmaterial":
        return (
            False,
            "irrelevant",
            "the excerpt does not add material support to any retained claim",
        )
    if not candidate.excerpt:
        return (
            False,
            "unavailable_content",
            "no acquired excerpt text was available when the package was built",
        )
    if candidate.availability == "unavailable":
        return (
            False,
            "unavailable_content",
            "the referenced source text was unavailable when the package was built",
        )
    if candidate.availability == "limited":
        return (
            False,
            "acquisition_limited",
            "a documented acquisition boundary limited what could be collected for this excerpt",
        )
    if not candidate.language:
        return (
            False,
            "acquisition_limited",
            "this material code excerpt is missing a required language field",
        )
    return True, None, None


def _build_image_exhibit(candidate: ImageCandidate, ids: ExhibitIds) -> ImageExhibit:
    return ImageExhibit(
        exhibit_id=ids.next_image(),
        candidate_id=candidate.candidate_id,
        source_id=candidate.source_id,
        reference=candidate.reference,
        alt_text=candidate.alt_text,
        caption=candidate.caption,
        provenance=candidate.provenance,
        claim_ids=candidate.claim_ids,
        limitations=candidate.limitations,
        privacy_state=candidate.privacy_state,
        privacy_attestation=candidate.privacy_attestation,
        alias_provenance=candidate.alias_provenance,
    )


def _build_code_exhibit(candidate: CodeExcerptCandidate, ids: ExhibitIds) -> CodeExcerptExhibit:
    review_codes = tuple(code for code in candidate.scan_codes if code in CODE_REVIEW_CODES)
    return CodeExcerptExhibit(
        exhibit_id=ids.next_code(),
        candidate_id=candidate.candidate_id,
        source_id=candidate.source_id,
        language=candidate.language,
        excerpt=candidate.excerpt,
        locator=candidate.locator,
        head_sha=candidate.head_sha,
        claim_ids=candidate.claim_ids,
        explanation=candidate.explanation,
        limitations=candidate.limitations,
        review_codes=review_codes,
    )


def _build_omission(candidate, reason: str, detail: str, ids: ExhibitIds) -> ExhibitOmission:
    privacy_state = getattr(candidate, "privacy_state", None)
    return ExhibitOmission(
        omission_id=ids.next_omission(),
        candidate_id=candidate.candidate_id,
        source_id=candidate.source_id,
        reason=reason,
        claim_ids=candidate.claim_ids,
        detail=detail,
        privacy_state=privacy_state,
    )


def _derive_delivery_status(omissions: Sequence) -> str:
    if any(omission.reason in _DELIVERY_FAILURE_REASONS for omission in omissions):
        return "degraded"
    return "complete"


def select_exhibits(candidates: Sequence, *, ids: object = None) -> ExhibitSelection:
    """Deduplicate, classify, and select the smallest complete exhibit set.

    Every canonical candidate (after `deduplicate_candidates`) resolves to
    exactly one included exhibit or one typed omission — there is no third
    outcome and nothing is silently dropped. An `irrelevant` omission is
    only ever produced for a `nonmaterial` candidate; every other omission
    reason means material evidence exists but could not be safely or
    reliably delivered. A candidate whose materiality is still
    `undetermined` is neither included nor omitted: selection raises
    `UndeterminedMaterialityError` instead, since `undetermined` is not a
    resolved judgment `irrelevant` may describe.
    """
    ids = ids or ExhibitIds()
    canonical = deduplicate_candidates(candidates)
    images = []
    code_excerpts = []
    omissions = []
    for candidate in canonical:
        if isinstance(candidate, ImageCandidate):
            include, reason, detail = _classify_image(candidate)
            if include:
                images.append(_build_image_exhibit(candidate, ids))
            else:
                omissions.append(_build_omission(candidate, reason, detail, ids))
        elif isinstance(candidate, CodeExcerptCandidate):
            include, reason, detail = _classify_code(candidate)
            if include:
                code_excerpts.append(_build_code_exhibit(candidate, ids))
            else:
                omissions.append(_build_omission(candidate, reason, detail, ids))
        else:
            raise ValueError("unknown candidate object: {0!r}".format(candidate))
    return ExhibitSelection(
        candidates=canonical,
        images=tuple(images),
        code_excerpts=tuple(code_excerpts),
        omissions=tuple(omissions),
        delivery_status=_derive_delivery_status(omissions),
    )


# --- Serialization -----------------------------------------------------------

# Final re-review Critical finding: prepared-candidate persistence (the
# `candidates` entry in a serialized `ExhibitSelection`) must never carry a
# code candidate's raw `excerpt` text — not even when `privacy_state` is
# `safe`. Only a safe, *included* `CodeExcerptExhibit` may carry the
# acquired excerpt; the candidate-persistence layer gets metadata and a
# content hash only, so a high-confidence credential caught by
# `scan_code_excerpt` (which deliberately never rewrites the excerpt it
# blocks) can never leak through `selection_to_dict`.


def _excerpt_content_sha256(excerpt: object) -> object:
    if not isinstance(excerpt, str) or not excerpt:
        return None
    return hashlib.sha256(excerpt.encode("utf-8")).hexdigest()


def _normalize_str_tuple(value: object) -> tuple:
    """Accept a tuple, list, or `None` of codes and return a tuple of strings."""
    if not value:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


def _scan_excerpt_codes(excerpt: object) -> tuple:
    """The scan verdict for one excerpt; empty for an absent or empty excerpt."""
    if not isinstance(excerpt, str) or not excerpt:
        return ()
    return tuple(scan_code_excerpt(excerpt)[1])


_WITHHELD_FIELD_MARKER = "[protected value removed: raw_field]"


def _withhold_protected_fields(result: dict, raw, field_names) -> None:
    """Replace any raw text field carrying a protected value with a marker.

    The raw inventory is a *public* artifact, and `excerpt` was not the only
    text on it. A locator, an image reference, and a provenance note are all
    free text supplied by whoever assembled the evidence, and all three were
    serialized verbatim — so a URL with embedded credentials, or a note that
    happens to quote an access key, left the process in the clear even
    though the candidate built from that same raw item correctly refused to
    publish it.

    The field is replaced rather than nulled. A locator is structurally a
    non-empty string, and a published inventory is meant to round-trip back
    through `RawImageEvidence`/`RawCodeEvidence`; nulling would either break
    that contract or, worse, read as "no locator was ever supplied" — a
    materially different and misleading claim than "a locator was supplied
    and is being withheld". The marker is the same one `scan_and_redact`
    writes, so a restored item is detected as protected again and stays
    blocked. Reconciliation is unaffected: it keys on `inventory_id`,
    `content_sha256`, and the scan codes, none of which are touched here.
    """
    for name in field_names:
        if _text_has_protected_value(getattr(raw, name, None)):
            result[name] = _WITHHELD_FIELD_MARKER


def _raw_image_evidence_to_jsonable(raw: "RawImageEvidence") -> dict:
    result = {}
    for field in fields(raw):
        result[field.name] = _to_jsonable(getattr(raw, field.name))
    _withhold_protected_fields(result, raw, ("reference", "locator", "provenance"))
    return result


def _raw_code_evidence_to_jsonable(raw: "RawCodeEvidence") -> dict:
    """Serialize raw code evidence, withholding a blocked excerpt entirely.

    The inventory is a *public* artifact: it travels in the same context
    file a reviewer reads and a tool consumes. Generic dataclass conversion
    published `excerpt` verbatim, which meant a scan-blocked excerpt — an
    AWS key, a token, or text carrying embedded instructions — left the
    process in the clear even though every downstream exhibit correctly
    refused to render it.

    Withholding the text does not weaken reconciliation. The inventory is
    the independent ground truth precisely because it is built separately
    from the package, and `excerpt_sha256` plus `excerpt_scan_codes` carry
    exactly the two facts reconciliation needs: which bytes were acquired,
    and what the scanner concluded about them.
    """
    result = {}
    for field in fields(raw):
        result[field.name] = _to_jsonable(getattr(raw, field.name))
    if raw.excerpt_withheld:
        result["excerpt"] = None
    _withhold_protected_fields(result, raw, ("locator",))
    return result


def _code_excerpt_candidate_to_jsonable(candidate: "CodeExcerptCandidate") -> dict:
    result = {}
    for field in fields(candidate):
        if field.name == "excerpt":
            continue
        result[field.name] = _to_jsonable(getattr(candidate, field.name))
    result["excerpt_sha256"] = _excerpt_content_sha256(candidate.excerpt)
    return result


def _to_jsonable(value):
    if isinstance(value, CodeExcerptCandidate):
        return _code_excerpt_candidate_to_jsonable(value)
    if isinstance(value, RawCodeEvidence):
        return _raw_code_evidence_to_jsonable(value)
    if isinstance(value, RawImageEvidence):
        return _raw_image_evidence_to_jsonable(value)
    if is_dataclass_instance(value):
        return {field.name: _to_jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, (tuple, list)):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    return value


def is_dataclass_instance(value) -> bool:
    return hasattr(value, "__dataclass_fields__") and not isinstance(value, type)


def selection_to_dict(selection: ExhibitSelection) -> dict:
    """Serialize one `ExhibitSelection` to a plain, JSON-able dict.

    Every nested dataclass (candidates, exhibits, omissions, attestations)
    is converted recursively; tuples become lists so the result round-trips
    through `json.dumps` unchanged. This is the shape Task 3's context
    integration and coverage validator consume.

    A `CodeExcerptCandidate` is the one exception to plain field-by-field
    conversion: its raw `excerpt` is never included at this layer (see
    `_code_excerpt_candidate_to_jsonable`); only the corresponding
    `CodeExcerptExhibit` — built only for a safe, included candidate — may
    carry the acquired excerpt text.
    """
    return _to_jsonable(selection)
