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
from typing import Sequence
from urllib.parse import urlsplit, urlunsplit
import re

from humanize_common.humanize_runtime import CODE_REVIEW_CODES, scan_and_redact, scan_code_excerpt

CANDIDATE_TYPES = ("image", "code_excerpt")
PRIVACY_STATES = ("safe", "blocked", "unknown")
MATERIALITY_STATES = ("material", "nonmaterial", "undetermined")
AVAILABILITY_STATES = ("available", "unavailable", "limited")
OMISSION_REASONS = (
    "privacy_blocked",
    "unsupported_host_reference",
    "unavailable_content",
    "acquisition_limited",
    "redundant",
    "irrelevant",
)
DELIVERY_STATES = ("complete", "degraded", "blocked")

# Omission reasons that mean "material evidence could not be delivered", as
# opposed to `redundant`/`irrelevant`, which mean "deliberately not selected".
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
    `nonmaterial` — it is not itself a value `redundant`/`irrelevant` may
    describe, since those omission reasons are valid only for `nonmaterial`
    candidates. Silently mapping `undetermined` to `irrelevant` would let
    potentially material evidence disappear from the selection without
    anyone resolving whether it actually is material. `select_exhibits`
    fails closed instead: it refuses to classify such a candidate at all
    until its materiality has been resolved.
    """

_ATTESTATION_AUTHORITIES = ("human", "host")

# A GitHub blob URL fragment such as `#L10-L20` or `#L10` identifies which
# lines the image or reference is about; every other fragment is presentation
# noise (an anchor into a rendered page) that does not identify content and
# is therefore dropped during normalization.
_LINE_ANCHOR_FRAGMENT_RE = re.compile(r"\AL\d+(?:-L\d+)?\Z")

# A code locator as observed looks like `repo/path/to/file.rb:120-128`,
# optionally already carrying `@<sha>`. Group 1 is the repo/path/line-range
# and group 2 is the optional embedded SHA.
_CODE_LOCATOR_RE = re.compile(r"\A(?P<body>[^@]+?)(?:@(?P<sha>[0-9A-Fa-f]+))?\Z")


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

    def __post_init__(self) -> None:
        if not self.inventory_id:
            raise ValueError("RawCodeEvidence.inventory_id must be non-empty")
        _validate_member("RawCodeEvidence.availability", self.availability, AVAILABILITY_STATES)
        _validate_member("RawCodeEvidence.materiality", self.materiality, MATERIALITY_STATES)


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


def reconcile_inventory(inventory: RawEvidenceInventory, prepared: Sequence) -> tuple:
    """Return every raw inventory ID with no matching prepared candidate.

    This is the enforcement point for "raw inventory is independent ground
    truth: the draft cannot author, remove, or replace it." A draft's own
    prepared-candidate list can look internally complete while still missing
    a raw screenshot or code locator; this function proves the one-to-one
    mapping against the raw inventory itself, not against the draft's own
    bookkeeping. Findings are returned in raw-inventory enumeration order
    (images, then code excerpts) for deterministic reporting.
    """
    prepared_ids = {candidate.inventory_id for candidate in prepared}
    missing = []
    for item in inventory.images + inventory.code_excerpts:
        if item.inventory_id not in prepared_ids:
            missing.append(item.inventory_id)
    return tuple(missing)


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
    reference: object  # str or None; resolvable attachment/URL, never base64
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
        """
        (alt_text_clean, caption_clean, provenance_clean, locator_clean), codes = _scan_texts(
            (alt_text, caption, raw.provenance, raw.locator)
        )
        limitations_clean, limitation_codes = _scan_texts(tuple(limitations))
        all_codes = _dedupe_tuple(tuple(codes) + tuple(limitation_codes))
        reference = raw.reference
        return cls(
            inventory_id=raw.inventory_id,
            candidate_id=candidate_id,
            source_id=raw.source_id,
            origin=raw.origin,
            reference=reference,
            locator=locator_clean if locator_clean is not None else raw.locator,
            normalized_locator=normalize_locator("image", raw.locator, reference=reference),
            content_sha256=raw.content_sha256,
            claim_ids=tuple(raw.claim_ids),
            materiality=raw.materiality,
            privacy_state=(
                raw.privacy_attestation.state if raw.privacy_attestation is not None else "unknown"
            ),
            availability=raw.availability,
            alt_text=alt_text_clean or "",
            caption=caption_clean or "",
            provenance=provenance_clean,
            limitations=limitations_clean,
            privacy_attestation=raw.privacy_attestation,
            scan_codes=all_codes,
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
        """
        excerpt_text, excerpt_codes = scan_code_excerpt(raw.excerpt)
        (explanation_clean, locator_clean), prose_codes = _scan_texts(
            (explanation, raw.locator)
        )
        limitations_clean, limitation_codes = _scan_texts(tuple(limitations))
        all_codes = _dedupe_tuple(
            tuple(excerpt_codes) + tuple(prose_codes) + tuple(limitation_codes)
        )
        privacy_state = "blocked" if "protected_value_excluded" in excerpt_codes else "safe"
        return cls(
            inventory_id=raw.inventory_id,
            candidate_id=candidate_id,
            source_id=raw.source_id,
            origin=raw.origin,
            locator=locator_clean if locator_clean is not None else raw.locator,
            normalized_locator=normalize_locator(
                "code_excerpt", raw.locator, head_sha=raw.head_sha
            ),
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
    netloc = parts.netloc.lower()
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
    return replace(
        canonical,
        alias_candidate_ids=alias_candidate_ids,
        alias_inventory_ids=alias_inventory_ids,
        source_ids=source_ids,
        claim_ids=claim_ids,
    )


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
    reference: str  # resolvable attachment or URL; never base64 or local-only
    alt_text: str
    caption: str
    provenance: object  # str or None
    claim_ids: tuple
    limitations: tuple
    privacy_state: str  # always "safe" for an included exhibit
    privacy_attestation: object  # ImagePrivacyAttestation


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
    if candidate.materiality == "nonmaterial":
        return False, "irrelevant", "the image does not add material support to any retained claim"
    if not _attestation_confirms_safe(candidate):
        return False, "privacy_blocked", _image_privacy_detail(candidate)
    if candidate.reference is None:
        return (
            False,
            "unsupported_host_reference",
            "no resolvable host reference or approved upload path exists for this local-only image",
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
    return True, None, None


def _classify_code(candidate: CodeExcerptCandidate) -> "tuple[bool, object, object]":
    if candidate.materiality == "undetermined":
        raise UndeterminedMaterialityError(
            "code excerpt candidate {0!r} has undetermined materiality; resolve it "
            "to material or nonmaterial before selection".format(candidate.candidate_id)
        )
    if candidate.materiality == "nonmaterial":
        return (
            False,
            "irrelevant",
            "the excerpt does not add material support to any retained claim",
        )
    if candidate.privacy_state != "safe":
        return (
            False,
            "privacy_blocked",
            "a high-confidence secret pattern was detected in this excerpt",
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
    outcome and nothing is silently dropped. `redundant`/`irrelevant`
    omissions are only ever produced for `nonmaterial` candidates; every
    other omission reason means material evidence exists but could not be
    safely or reliably delivered. A candidate whose materiality is still
    `undetermined` is neither included nor omitted: selection raises
    `UndeterminedMaterialityError` instead, since `undetermined` is not a
    resolved judgment `redundant`/`irrelevant` may describe.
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


def _to_jsonable(value):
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
    """
    return _to_jsonable(selection)
