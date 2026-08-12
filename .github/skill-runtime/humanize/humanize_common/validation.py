"""Deterministic validation of one serialized evidence exhibit package.

This module answers exactly one question: does this package account for its
own evidence? It proves structure, coverage accounting, and referential
integrity against the raw inventory, which is independent ground truth the
draft may neither author nor edit. It cannot prove that an image or excerpt
semantically supports a claim, that a caption is the best explanation, or
that the smallest complete set was chosen — the critic and the human
reviewer keep those judgments.

Everything here is a reuse of `humanize_common.exhibits`, never a second
implementation of it. Expected candidates come from `prepare_candidates`
and `deduplicate_candidates`; one-to-one reconciliation comes from
`reconcile_inventory`; expected include-or-omit outcomes come from running
`select_exhibits` over the single candidate in question. When this module
and `exhibits` would ever disagree, `exhibits` is right by construction.

Findings name a category and, at most, an identifier. They never carry a
supplied value, so a finding can be printed next to a blocked package
without becoming the leak it was reporting.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, fields
from urllib.parse import urlsplit

from . import exhibits
from .humanize_runtime import CODE_REVIEW_CODES, scan_and_redact

__all__ = [
    "BLOCKING_CATEGORIES",
    "REVIEW_CATEGORIES",
    "EXHIBIT_CATEGORIES",
    "ExhibitFinding",
    "derive_delivery_status",
    "validate_exhibit_context",
]


REVIEW_CATEGORIES = frozenset({"code_assignment_review"})

BLOCKING_CATEGORIES = frozenset(
    {
        "package_shape",
        "inventory_reconciliation",
        "candidate_coverage",
        "alias_resolution",
        "duplicate_id",
        "source_reference",
        "claim_reference",
        "exhibit_type",
        "image_reference",
        "image_fields",
        "image_privacy",
        "locator_provenance",
        "code_fields",
        "code_privacy",
        "omission_reason",
        "omission_semantics",
        "delivery_status",
        "dossier_structure",
    }
)

EXHIBIT_CATEGORIES = frozenset(BLOCKING_CATEGORIES | REVIEW_CATEGORIES)

_DELIVERY_FAILURE_REASONS = frozenset(
    {"privacy_blocked", "unsupported_host_reference", "unavailable_content", "acquisition_limited"}
)

_NONMATERIAL_REASONS = frozenset({"irrelevant"})

_PACKAGE_KEYS = ("candidates", "images", "code_excerpts", "omissions", "delivery_status")

_IMAGE_OMISSION_CATEGORY = {
    "privacy_blocked": "image_privacy",
    "unsupported_host_reference": "image_reference",
    "unavailable_content": "image_fields",
    "acquisition_limited": "image_fields",
    "irrelevant": "omission_semantics",
}

_CODE_OMISSION_CATEGORY = {
    "privacy_blocked": "code_privacy",
    "unsupported_host_reference": "locator_provenance",
    "unavailable_content": "code_fields",
    "acquisition_limited": "code_fields",
    "irrelevant": "omission_semantics",
}

# Raw-grounded fields compared for a merged canonical candidate, which
# `reconcile_inventory` cannot check one-to-one because a merge deliberately
# folds several raw items into one candidate. Draft-authored fields
# (`alt_text`, `caption`, `explanation`, `limitations`) are excluded for the
# same reason `reconcile_inventory` excludes them: there is no raw ground
# truth to hold them to.
_MERGED_COMPARED_FIELDS = (
    "source_id",
    "origin",
    "reference",
    "locator",
    "normalized_locator",
    "content_sha256",
    "claim_ids",
    "materiality",
    "privacy_state",
    "availability",
    "provenance",
    "privacy_attestation",
    "scan_codes",
    "alias_inventory_ids",
    "source_ids",
    "alias_provenance",
    "language",
    "head_sha",
)


@dataclass(frozen=True)
class ExhibitFinding:
    """One deterministic package defect, named by category and identifier."""

    category: str
    subject: str = ""
    detail: str = ""

    def sort_key(self) -> tuple:
        return (self.category, self.subject, self.detail)

    def as_dict(self) -> dict:
        return {"category": self.category, "subject": self.subject, "detail": self.detail}


# --- Safe identifiers --------------------------------------------------------


def _safe_id(value: object) -> str:
    """Return an identifier safe to print in a finding, or an empty string.

    An identifier is supplied data too. If scanning flags it, or it is long
    enough to be carrying content rather than naming something, the finding
    reports the category alone rather than becoming the leak it exists to
    report.
    """
    if not isinstance(value, str) or not value or len(value) > 64:
        return ""
    _, codes = scan_and_redact(value)
    if codes:
        return ""
    return value


def _finding(category: str, subject: object, detail: str) -> ExhibitFinding:
    return ExhibitFinding(category=category, subject=_safe_id(subject), detail=detail)


# --- Input coercion ----------------------------------------------------------


def _tuple(value: object) -> tuple:
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(value)
    return (value,)


def _attestation_from(value: object):
    if value is None:
        return None
    if isinstance(value, exhibits.ImagePrivacyAttestation):
        return value
    if not isinstance(value, dict):
        raise ValueError("privacy attestation must be an object")
    names = {field.name for field in fields(exhibits.ImagePrivacyAttestation)}
    if set(value) != names:
        raise ValueError("privacy attestation fields do not match the required shape")
    return exhibits.ImagePrivacyAttestation(**value)


def _raw_image_from(value: object):
    if isinstance(value, exhibits.RawImageEvidence):
        return value
    if not isinstance(value, dict):
        raise ValueError("raw image evidence must be an object")
    names = {field.name for field in fields(exhibits.RawImageEvidence)}
    if set(value) != names:
        raise ValueError("raw image evidence fields do not match the required shape")
    payload = dict(value)
    payload["claim_ids"] = _tuple(payload.get("claim_ids"))
    payload["privacy_attestation"] = _attestation_from(payload.get("privacy_attestation"))
    return exhibits.RawImageEvidence(**payload)


def _raw_code_from(value: object):
    if isinstance(value, exhibits.RawCodeEvidence):
        return value
    if not isinstance(value, dict):
        raise ValueError("raw code evidence must be an object")
    names = {field.name for field in fields(exhibits.RawCodeEvidence)}
    if set(value) != names:
        raise ValueError("raw code evidence fields do not match the required shape")
    payload = dict(value)
    payload["claim_ids"] = _tuple(payload.get("claim_ids"))
    payload["excerpt_scan_codes"] = _tuple(payload.get("excerpt_scan_codes"))
    # A published inventory withholds a blocked excerpt as `null`. The
    # dataclass models an absent excerpt as the empty string so that every
    # length, scan, and digest path sees the same thing; the digest and the
    # recorded scan codes are what survive the withholding.
    if payload.get("excerpt") is None:
        payload["excerpt"] = ""
    return exhibits.RawCodeEvidence(**payload)


def _coerce_inventory(inventory: object):
    if inventory is None:
        return None
    if isinstance(inventory, exhibits.RawEvidenceInventory):
        return inventory
    if not isinstance(inventory, dict):
        raise ValueError("raw inventory must be an object")
    if set(inventory) - {"images", "code_excerpts"}:
        raise ValueError("raw inventory carries unknown fields")
    return exhibits.inventory_from_raw(
        images=tuple(_raw_image_from(item) for item in _tuple(inventory.get("images"))),
        code_excerpts=tuple(_raw_code_from(item) for item in _tuple(inventory.get("code_excerpts"))),
    )


def _candidate_type_of_dict(data: dict) -> str:
    if "excerpt_sha256" in data or "head_sha" in data or "language" in data:
        return "code_excerpt"
    return "image"


def _candidate_from_dict(data: dict, expected, raw=None):
    """Rebuild one typed candidate so Task 1 can reconcile it against raw.

    A serialized code candidate deliberately never carries its excerpt text,
    only `excerpt_sha256`. The excerpt is restored from the matching raw
    item when — and only when — the supplied hash proves it is the same
    text; otherwise a sentinel is used so `reconcile_inventory` reports the
    excerpt as mutated instead of silently accepting a substitution.

    The authority for that comparison is the raw item's own
    `excerpt_sha256`, not a hash recomputed from `expected.excerpt`. When
    an excerpt is withheld because it is blocked, the raw text is gone but
    its digest is not — and a digest is exactly what is needed to tell "the
    same bytes we acquired" from "different bytes".
    """
    kind = _candidate_type_of_dict(data)
    cls = exhibits.CodeExcerptCandidate if kind == "code_excerpt" else exhibits.ImageCandidate
    names = {field.name for field in fields(cls)}
    payload = dict(data)
    supplied_hash = payload.pop("excerpt_sha256", None)
    if kind == "code_excerpt":
        expected_excerpt = getattr(expected, "excerpt", None)
        authoritative_hash = getattr(raw, "excerpt_sha256", None)
        if authoritative_hash is None and isinstance(expected_excerpt, str):
            authoritative_hash = _sha256(expected_excerpt)
        if supplied_hash is not None and supplied_hash == authoritative_hash:
            payload["excerpt"] = expected_excerpt if isinstance(expected_excerpt, str) else ""
        elif supplied_hash is None and authoritative_hash is None:
            payload["excerpt"] = expected_excerpt if isinstance(expected_excerpt, str) else ""
        else:
            payload["excerpt"] = "\x00 excerpt content hash does not match the raw inventory"
    if set(payload) - names or names - set(payload):
        raise ValueError("candidate fields do not match the required shape")
    for name in ("claim_ids", "limitations", "scan_codes", "alias_candidate_ids",
                 "alias_inventory_ids", "source_ids", "alias_provenance"):
        if name in payload:
            payload[name] = _tuple(payload[name])
    if kind == "image":
        payload["privacy_attestation"] = _attestation_from(payload.get("privacy_attestation"))
    return cls(**payload)


def _sha256(text: str) -> object:
    if not text:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- Public helpers ----------------------------------------------------------


def derive_delivery_status(data: object) -> str:
    """Recompute the delivery status a package's own omissions imply."""
    omissions = ()
    if isinstance(data, dict):
        omissions = _tuple(data.get("omissions"))
    for omission in omissions:
        reason = omission.get("reason") if isinstance(omission, dict) else None
        if reason in _DELIVERY_FAILURE_REASONS:
            return "degraded"
    return "complete"


# --- Reconciliation ----------------------------------------------------------


def _expected_canonical(inventory) -> dict:
    canonical = exhibits.deduplicate_candidates(exhibits.prepare_candidates(inventory))
    return {candidate.inventory_id: candidate for candidate in canonical}


def _restricted_inventory(inventory, excluded: set):
    return exhibits.inventory_from_raw(
        images=tuple(item for item in inventory.images if item.inventory_id not in excluded),
        code_excerpts=tuple(
            item for item in inventory.code_excerpts if item.inventory_id not in excluded
        ),
    )


def _reconcile(inventory, candidates, expected_by_inventory, findings) -> None:
    merged_ids = set()
    unmerged = []
    for candidate in candidates:
        aliases = set(candidate.alias_inventory_ids)
        if aliases:
            merged_ids.add(candidate.inventory_id)
            merged_ids.update(aliases)
        else:
            unmerged.append(candidate)

    for finding in exhibits.reconcile_inventory(
        _restricted_inventory(inventory, merged_ids), tuple(unmerged)
    ):
        findings.append(
            _finding("inventory_reconciliation", finding.inventory_id, finding.kind)
        )

    for candidate in candidates:
        if not candidate.alias_inventory_ids:
            continue
        expected = expected_by_inventory.get(candidate.inventory_id)
        if expected is None:
            findings.append(
                _finding(
                    "alias_resolution",
                    candidate.inventory_id,
                    "merged candidate does not correspond to a canonical raw item",
                )
            )
            continue
        if tuple(candidate.alias_inventory_ids) != tuple(expected.alias_inventory_ids):
            findings.append(
                _finding(
                    "alias_resolution",
                    candidate.inventory_id,
                    "declared duplicate aliases do not match the raw inventory",
                )
            )
        if type(candidate) is not type(expected):
            findings.append(
                _finding("inventory_reconciliation", candidate.inventory_id, "type_mutated")
            )
            continue
        for name in _MERGED_COMPARED_FIELDS:
            if not hasattr(expected, name):
                continue
            if getattr(candidate, name) != getattr(expected, name):
                findings.append(
                    _finding(
                        "inventory_reconciliation",
                        candidate.inventory_id,
                        "{0}_mutated".format(name),
                    )
                )
        if getattr(candidate, "excerpt", None) != getattr(expected, "excerpt", None):
            findings.append(
                _finding("inventory_reconciliation", candidate.inventory_id, "excerpt_mutated")
            )


# --- Identifier and reference integrity --------------------------------------


def _check_unique_ids(data: dict, candidates, findings) -> None:
    for label, values in (
        (
            "candidate",
            [candidate.candidate_id for candidate in candidates]
            + [
                alias
                for candidate in candidates
                for alias in candidate.alias_candidate_ids
            ],
        ),
        (
            "exhibit",
            [
                item.get("exhibit_id")
                for item in _tuple(data.get("images")) + _tuple(data.get("code_excerpts"))
                if isinstance(item, dict)
            ],
        ),
        (
            "omission",
            [
                item.get("omission_id")
                for item in _tuple(data.get("omissions"))
                if isinstance(item, dict)
            ],
        ),
    ):
        seen = set()
        for value in values:
            if value in seen:
                findings.append(
                    _finding("duplicate_id", value, "{0} id is used more than once".format(label))
                )
            seen.add(value)


def _check_references(source_ids, claim_ids, entries, findings) -> None:
    known_sources = set(source_ids or ())
    known_claims = set(claim_ids or ())
    for category, subject, entry_sources, entry_claims in entries:
        for source_id in entry_sources:
            if source_id is None:
                continue
            if source_id not in known_sources:
                findings.append(
                    _finding("source_reference", subject, "source id is not a known source")
                )
        for claim_id in entry_claims:
            if claim_id not in known_claims:
                findings.append(
                    _finding("claim_reference", subject, "claim id is not a known claim")
                )


def _reference_is_resolvable(reference: object) -> bool:
    if not isinstance(reference, str) or not reference:
        return False
    parts = urlsplit(reference)
    if parts.scheme.lower() != "https":
        return False
    try:
        host = parts.hostname or ""
    except ValueError:
        return False
    return bool(host)


# --- Exhibit checks ----------------------------------------------------------


def _expected_outcome(candidate):
    """Ask Task 1 what this one candidate is entitled to, on its own."""
    try:
        selection = exhibits.select_exhibits((candidate,))
    except exhibits.UndeterminedMaterialityError:
        return "undetermined", None
    if selection.images or selection.code_excerpts:
        return "included", None
    return "omitted", selection.omissions[0].reason


def _check_image_exhibit(item, candidate, findings) -> None:
    subject = item.get("exhibit_id")
    outcome, reason = _expected_outcome(candidate)
    if outcome != "included":
        category = _IMAGE_OMISSION_CATEGORY.get(reason, "image_fields")
        if outcome == "undetermined":
            category = "omission_semantics"
        findings.append(
            _finding(category, subject, "included image is not eligible for inclusion")
        )
    if item.get("reference") != candidate.reference:
        findings.append(
            _finding(
                "image_reference", subject, "image reference is not an exact raw inventory member"
            )
        )
    elif not _reference_is_resolvable(item.get("reference")):
        findings.append(
            _finding("image_reference", subject, "image reference is not a resolvable https URL")
        )
    for field_name in ("alt_text", "caption"):
        value = item.get(field_name)
        if not isinstance(value, str) or not value.strip():
            findings.append(
                _finding("image_fields", subject, "image {0} is empty".format(field_name))
            )
    if item.get("provenance") != candidate.provenance:
        findings.append(
            _finding("image_fields", subject, "image provenance does not match its candidate")
        )
    if _tuple(item.get("limitations")) != tuple(candidate.limitations):
        findings.append(
            _finding("image_fields", subject, "image limitations do not match its candidate")
        )
    if _tuple(item.get("claim_ids")) != tuple(candidate.claim_ids):
        findings.append(
            _finding("image_fields", subject, "image claim ids do not match its candidate")
        )
    if item.get("privacy_state") != "safe" or candidate.privacy_state != "safe":
        findings.append(
            _finding("image_privacy", subject, "included image is not attested safe")
        )
    attestation = candidate.privacy_attestation
    if (
        attestation is None
        or attestation.state != "safe"
        or attestation.authority not in ("human", "host")
        or attestation.inventory_id != candidate.inventory_id
    ):
        findings.append(
            _finding(
                "image_privacy",
                subject,
                "included image has no matching human or host safe attestation",
            )
        )


def _check_code_exhibit(item, candidate, findings) -> None:
    subject = item.get("exhibit_id")
    outcome, reason = _expected_outcome(candidate)
    if outcome != "included":
        category = _CODE_OMISSION_CATEGORY.get(reason, "code_fields")
        if outcome == "undetermined":
            category = "omission_semantics"
        findings.append(
            _finding(category, subject, "included excerpt is not eligible for inclusion")
        )
    if item.get("locator") != candidate.locator:
        findings.append(
            _finding(
                "locator_provenance",
                subject,
                "code locator is not an exact raw inventory member",
            )
        )
    if item.get("head_sha") != candidate.head_sha:
        findings.append(
            _finding("locator_provenance", subject, "code head sha does not match the raw item")
        )
    language = item.get("language")
    if not isinstance(language, str) or not language.strip():
        findings.append(_finding("code_fields", subject, "code exhibit has no language"))
    excerpt = item.get("excerpt")
    if not isinstance(excerpt, str) or not excerpt.strip():
        findings.append(_finding("code_fields", subject, "code exhibit has no excerpt"))
    elif excerpt != candidate.excerpt:
        findings.append(
            _finding("code_fields", subject, "code excerpt does not match the acquired content")
        )
    if _tuple(item.get("claim_ids")) != tuple(candidate.claim_ids):
        findings.append(
            _finding("code_fields", subject, "code claim ids do not match its candidate")
        )
    if candidate.privacy_state != "safe":
        findings.append(
            _finding("code_privacy", subject, "included excerpt is not privacy safe")
        )
    for code in _tuple(item.get("review_codes")):
        if code in CODE_REVIEW_CODES:
            findings.append(
                _finding("code_assignment_review", subject, "excerpt needs a human review decision")
            )


def _check_omission(item, candidate, findings) -> None:
    subject = item.get("omission_id")
    reason = item.get("reason")
    if reason not in exhibits.OMISSION_REASONS:
        findings.append(_finding("omission_reason", subject, "omission reason is not in the enum"))
        return
    outcome, expected_reason = _expected_outcome(candidate)
    if outcome == "included":
        findings.append(
            _finding("omission_semantics", subject, "omitted candidate was eligible for inclusion")
        )
    elif outcome == "undetermined":
        findings.append(
            _finding("omission_semantics", subject, "candidate materiality is still undetermined")
        )
    elif reason != expected_reason:
        findings.append(
            _finding("omission_semantics", subject, "omission reason contradicts observed state")
        )
    if reason in _NONMATERIAL_REASONS and candidate.materiality == "material":
        findings.append(
            _finding("omission_semantics", subject, "material candidate omitted as nonmaterial")
        )
    if _tuple(item.get("claim_ids")) != tuple(candidate.claim_ids):
        findings.append(
            _finding("omission_semantics", subject, "omission claim ids do not match its candidate")
        )
    detail = item.get("detail")
    if not isinstance(detail, str) or not detail.strip():
        findings.append(_finding("omission_semantics", subject, "omission carries no safe detail"))


# --- Dossier structure -------------------------------------------------------


def _prose_lines(dossier: str) -> list:
    """The dossier's own lines, with every fenced excerpt body removed.

    A `##` inside a fence is source — a Ruby comment, a Markdown sample, a
    shell prompt — and reading it as a section heading made a perfectly
    well-formed dossier fail the structure contract purely because of what
    it quoted. Fences are matched by their exact backtick run so a shorter
    run inside a longer fence stays excerpt content.
    """
    lines = []
    open_fence = None
    for line in dossier.splitlines():
        if open_fence is None:
            if line.startswith("```"):
                open_fence = line[: len(line) - len(line.lstrip("`"))]
                continue
            lines.append(line)
        elif line.strip() == open_fence:
            open_fence = None
    return lines


def _check_dossier(dossier: str, findings) -> None:
    from .rendering import CODE_SUBSECTION, DOSSIER_SECTIONS_DEFAULT, IMAGE_SUBSECTION

    lines = _prose_lines(dossier)
    top_level = [line[3:].strip() for line in lines if line.startswith("## ")]
    if tuple(top_level) != tuple(DOSSIER_SECTIONS_DEFAULT):
        findings.append(
            _finding("dossier_structure", "", "dossier does not preserve the four section contract")
        )
        return
    ledger = lines.index("## {0}".format(DOSSIER_SECTIONS_DEFAULT[1]))
    following = lines.index("## {0}".format(DOSSIER_SECTIONS_DEFAULT[2]))
    for subsection in (IMAGE_SUBSECTION, CODE_SUBSECTION):
        heading = "### {0}".format(subsection)
        if heading in lines and not (ledger < lines.index(heading) < following):
            findings.append(
                _finding(
                    "dossier_structure",
                    "",
                    "exhibit subsection is not nested inside the evidence ledger",
                )
            )


# --- Public API --------------------------------------------------------------


def validate_exhibit_context(
    inventory: object,
    data: object,
    source_ids: object,
    claim_ids: object,
    *,
    dossier: object = None,
) -> tuple:
    """Validate one serialized exhibit package against its raw inventory.

    Returns a deterministic, ordered tuple of `ExhibitFinding`. An empty
    tuple is the only "this package accounts for its evidence" result.
    Categories in `BLOCKING_CATEGORIES` block the package; the single
    `REVIEW_CATEGORIES` member marks a lower-confidence code assignment
    match that a human must decide, not a defect.
    """
    findings = []

    if not isinstance(data, dict):
        return (ExhibitFinding("package_shape", "", "package must be an object"),)
    unknown = set(data) - set(_PACKAGE_KEYS)
    if unknown:
        findings.append(_finding("package_shape", "", "package carries unknown fields"))
    for key in _PACKAGE_KEYS:
        if key not in data:
            findings.append(_finding("package_shape", key, "package is missing a required field"))
    if findings:
        return _ordered(findings)

    try:
        raw = _coerce_inventory(inventory)
    except (ValueError, TypeError):
        return (ExhibitFinding("package_shape", "", "raw inventory does not match its shape"),)

    has_content = any(
        _tuple(data.get(key)) for key in ("candidates", "images", "code_excerpts", "omissions")
    )
    if raw is None:
        if has_content:
            findings.append(
                _finding(
                    "inventory_reconciliation",
                    "",
                    "package carries exhibits with no raw inventory to reconcile against",
                )
            )
        return _ordered(findings)

    expected_by_inventory = _expected_canonical(raw)
    raw_by_inventory = {}
    for item in tuple(raw.images) + tuple(raw.code_excerpts):
        raw_by_inventory.setdefault(item.inventory_id, item)

    candidates = []
    for item in _tuple(data.get("candidates")):
        if not isinstance(item, dict):
            findings.append(_finding("package_shape", "", "candidate must be an object"))
            continue
        try:
            inventory_id = item.get("inventory_id")
            candidates.append(
                _candidate_from_dict(
                    item,
                    expected_by_inventory.get(inventory_id),
                    raw_by_inventory.get(inventory_id),
                )
            )
        except (ValueError, TypeError):
            findings.append(
                _finding(
                    "package_shape",
                    item.get("candidate_id"),
                    "candidate does not match the required shape",
                )
            )
    if findings:
        return _ordered(findings)

    _reconcile(raw, candidates, expected_by_inventory, findings)
    _check_unique_ids(data, candidates, findings)

    by_candidate_id = {}
    for candidate in candidates:
        by_candidate_id.setdefault(candidate.candidate_id, candidate)

    resolutions = {}
    entries = []
    for key, checker, kind in (
        ("images", _check_image_exhibit, exhibits.ImageCandidate),
        ("code_excerpts", _check_code_exhibit, exhibits.CodeExcerptCandidate),
        ("omissions", _check_omission, None),
    ):
        for item in _tuple(data.get(key)):
            if not isinstance(item, dict):
                findings.append(_finding("package_shape", key, "entry must be an object"))
                continue
            candidate_id = item.get("candidate_id")
            subject = item.get("exhibit_id") or item.get("omission_id")
            resolutions[candidate_id] = resolutions.get(candidate_id, 0) + 1
            candidate = by_candidate_id.get(candidate_id)
            if candidate is None:
                findings.append(
                    _finding(
                        "candidate_coverage", subject, "entry references an unknown candidate"
                    )
                )
                continue
            if kind is not None and not isinstance(candidate, kind):
                findings.append(
                    _finding("exhibit_type", subject, "exhibit type does not match candidate type")
                )
                continue
            entries.append(
                (
                    subject,
                    _tuple(item.get("source_id") and (item.get("source_id"),)),
                    _tuple(item.get("claim_ids")),
                )
            )
            checker(item, candidate, findings)

    for candidate in candidates:
        entries.append(
            (
                candidate.candidate_id,
                (candidate.source_id,) + tuple(candidate.source_ids),
                tuple(candidate.claim_ids),
            )
        )
        count = resolutions.get(candidate.candidate_id, 0)
        if count == 0:
            findings.append(
                _finding(
                    "candidate_coverage",
                    candidate.candidate_id,
                    "candidate resolves to neither an exhibit nor an omission",
                )
            )
        elif count > 1:
            findings.append(
                _finding(
                    "candidate_coverage",
                    candidate.candidate_id,
                    "candidate resolves more than once",
                )
            )

    _check_references(
        source_ids,
        claim_ids,
        [(None, subject, sources, claims) for subject, sources, claims in entries],
        findings,
    )

    # The dossier check runs first because `dossier_structure` is itself a
    # blocking category: a package whose dossier lost a required section is
    # genuinely blocked, and the status check below needs to know that.
    if isinstance(dossier, str):
        _check_dossier(dossier, findings)

    status = data.get("delivery_status")
    if status not in exhibits.DELIVERY_STATES:
        findings.append(_finding("delivery_status", "", "delivery status is not in the enum"))
    else:
        # `blocked` is a validation-stage verdict, not a third flavour of
        # omission. `derive_delivery_status` only reads omissions, so it can
        # only ever answer `complete` or `degraded`; comparing a truthful
        # `blocked` against it produced a second, misleading finding stacked
        # on top of the real integrity or coverage failure. A package is
        # entitled to call itself blocked exactly when it does not validate,
        # and is not entitled to call itself blocked when it does.
        blocking = any(finding.category in BLOCKING_CATEGORIES for finding in findings)
        if status == "blocked":
            if not blocking:
                findings.append(
                    _finding(
                        "delivery_status",
                        "",
                        "delivery status is blocked but the package carries no blocking finding",
                    )
                )
        elif not blocking and status != derive_delivery_status(data):
            findings.append(
                _finding("delivery_status", "", "delivery status contradicts the recorded omissions")
            )

    return _ordered(findings)


def _ordered(findings) -> tuple:
    unique = {finding for finding in findings}
    return tuple(sorted(unique, key=lambda finding: finding.sort_key()))
