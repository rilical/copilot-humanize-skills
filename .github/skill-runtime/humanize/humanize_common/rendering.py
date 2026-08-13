"""Deterministic Markdown rendering for the evidence dossier.

This module turns one `exhibits.ExhibitSelection` into the dossier's
Markdown body. It renders; it never decides. Inclusion, omission, privacy,
and delivery status were all resolved by `humanize_common.exhibits`, and
this module must not revisit any of those judgments — it may only refuse to
render something it cannot render safely.

Two structural rules are load-bearing and are asserted by the tests:

1. The dossier has exactly four top-level `##` sections, always in the
   order given by `DOSSIER_SECTIONS_DEFAULT`. Evidence exhibits never add a
   fifth top-level section.
2. `### Evidence media` and `### Focused source excerpts` are *nested*
   inside `## Evidence ledger`. They appear only when that subsection has
   at least one included exhibit or one typed omission to show, so the
   renderer never emits an empty heading.

Everything rendered is supplied. The renderer fabricates no locator,
caption, alt text, SHA, line number, provenance, or count, and it never
emits a placeholder, a local path, a mask, a redaction result, or
success-shaped attachment language.
"""

from __future__ import annotations

import re

from .humanize_runtime import CODE_REVIEW_CODES, scan_and_redact, scan_code_excerpt

__all__ = [
    "DOSSIER_SECTIONS_DEFAULT",
    "IMAGE_SUBSECTION",
    "CODE_SUBSECTION",
    "UnsafeRenderError",
    "render_dossier",
]


DOSSIER_SECTIONS_DEFAULT = (
    "Decision summary",
    "Evidence ledger",
    "Conflicts and unknowns",
    "Review map",
)

IMAGE_SUBSECTION = "Evidence media"
CODE_SUBSECTION = "Focused source excerpts"

_WHITESPACE = re.compile(r"\s+")
_BACKTICK_RUN = re.compile(r"`+")
_UNSAFE_REFERENCE = re.compile(r"[\s<>()\[\]\\\x00-\x1f]")


class UnsafeRenderError(ValueError):
    """Raised when a value cannot be rendered without violating a hard stop.

    The renderer fails closed rather than emitting a protected literal, a
    rewritten "sanitized" copy of one, a placeholder, or a local path. The
    message names the field and the category only; it never carries the
    offending value.
    """


# --- Safe text ---------------------------------------------------------------


def _scan_text(label: str, value: object) -> str:
    """Return supplied prose exactly, or fail closed if scanning flags it.

    `scan_and_redact` rewrites a protected literal into a category marker.
    A dossier must not carry that marker either: a masked or "sanitized"
    value in a human-facing draft reads as a safety claim the renderer has
    no authority to make. So a scanner hit is a hard stop here, not a
    rewrite — the caller must fix the candidate upstream.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise UnsafeRenderError("{0} must be text".format(label))
    cleaned, codes = scan_and_redact(value)
    if codes:
        raise UnsafeRenderError(
            "{0} cannot be rendered: scanning reported {1}".format(label, ", ".join(sorted(codes)))
        )
    return cleaned


def _scan_excerpt(exhibit_id: str, value: object) -> str:
    """Return an acquired excerpt exactly, or refuse to render it.

    A code excerpt is scanned with `scan_code_excerpt`, never with
    `scan_and_redact`: the acquired lines must stay byte-for-byte exact, so
    a rewritten copy is not an option. A high-confidence hit is a hard block
    on rendering at all; the deliberately low-confidence
    `sensitive_assignment_review` category is a visible reviewer finding
    that leaves the excerpt intact.
    """
    if not isinstance(value, str):
        raise UnsafeRenderError("code exhibit {0} excerpt must be text".format(exhibit_id))
    text, codes = scan_code_excerpt(value)
    blocking = tuple(code for code in codes if code not in CODE_REVIEW_CODES)
    if blocking:
        raise UnsafeRenderError(
            "code exhibit {0} cannot be rendered: scanning reported {1}".format(
                exhibit_id, ", ".join(sorted(blocking))
            )
        )
    return text


def _one_line(label: str, value: object) -> str:
    text = _scan_text(label, value)
    return _WHITESPACE.sub(" ", text).strip()


def _inline(label: str, value: object) -> str:
    """One-line text safe to place inside a Markdown link or image label."""
    return _one_line(label, value).replace("[", r"\[").replace("]", r"\]")


def _reference(label: str, value: object) -> str:
    text = _one_line(label, value)
    if not text.startswith("https://") or _UNSAFE_REFERENCE.search(text):
        # Selection only ever builds an image exhibit for a resolvable HTTPS
        # reference, so reaching here means the selection was tampered with
        # after the fact. Never fall back to a locator or a local path.
        raise UnsafeRenderError("{0} is not a renderable https reference".format(label))
    return text


def _joined_claims(claim_ids: object) -> str:
    return ", ".join(str(claim_id) for claim_id in (claim_ids or ()))


def _fence_for(excerpt: str) -> str:
    longest = max((len(run) for run in _BACKTICK_RUN.findall(excerpt)), default=0)
    return "`" * max(3, longest + 1)


def _code_locator(exhibit) -> str:
    locator = _one_line("code excerpt locator", exhibit.locator)
    head_sha = _one_line("code excerpt head_sha", exhibit.head_sha)
    if head_sha and "@" not in locator:
        return "{0}@{1}".format(locator, head_sha)
    return locator


# --- Blocks ------------------------------------------------------------------


def _image_block(exhibit) -> list:
    caption = _one_line("image caption", exhibit.caption)
    alt_text = _inline("image alt text", exhibit.alt_text)
    reference = _reference("image reference", exhibit.reference)
    if not caption or not alt_text:
        raise UnsafeRenderError(
            "image exhibit {0} is missing a required caption or alt text".format(
                exhibit.exhibit_id
            )
        )
    lines = [
        "#### {0} — {1}".format(exhibit.exhibit_id, caption),
        "",
        "![{0}]({1})".format(alt_text, reference),
        "",
    ]
    provenance = _one_line("image provenance", exhibit.provenance)
    if provenance:
        lines.append("Provenance: {0}".format(provenance))
    for alias in exhibit.alias_provenance:
        alias_text = _one_line("image alias provenance", alias)
        if alias_text:
            lines.append("Also reported as: {0}".format(alias_text))
    claims = _joined_claims(exhibit.claim_ids)
    if claims:
        lines.append("Supports: {0}".format(claims))
    for limitation in exhibit.limitations:
        limitation_text = _one_line("image limitation", limitation)
        if limitation_text:
            lines.append("Limitation: {0}".format(limitation_text))
    return lines


def _code_block(exhibit) -> list:
    explanation = _one_line("code excerpt explanation", exhibit.explanation)
    excerpt = _scan_excerpt(exhibit.exhibit_id, exhibit.excerpt)
    if not excerpt:
        raise UnsafeRenderError(
            "code exhibit {0} carries no excerpt text".format(exhibit.exhibit_id)
        )
    lines = ["#### {0} — {1}".format(exhibit.exhibit_id, _code_locator(exhibit)), ""]
    if explanation:
        lines.extend([explanation, ""])
    claims = _joined_claims(exhibit.claim_ids)
    if claims:
        lines.append("Supports: {0}".format(claims))
    for limitation in exhibit.limitations:
        limitation_text = _one_line("code excerpt limitation", limitation)
        if limitation_text:
            lines.append("Limitation: {0}".format(limitation_text))
    for code in exhibit.review_codes:
        lines.append("Reviewer check: {0}".format(_one_line("code review code", code)))
    if lines[-1] != "":
        lines.append("")
    fence = _fence_for(excerpt)
    language = _one_line("code excerpt language", exhibit.language)
    lines.append("{0}{1}".format(fence, language))
    lines.extend(excerpt.split("\n"))
    lines.append(fence)
    return lines


def _omission_block(omission) -> list:
    lines = [
        "#### {0} — {1}".format(omission.omission_id, omission.reason),
        "",
        "Candidate {0} was not included.".format(omission.candidate_id),
    ]
    claims = _joined_claims(omission.claim_ids)
    if claims:
        lines.append("Affected claims: {0}".format(claims))
    detail = _one_line("omission detail", omission.detail)
    if detail:
        lines.append("Detail: {0}".format(detail))
    return lines


# --- Subsections -------------------------------------------------------------


def _candidate_kinds(selection) -> dict:
    """Map every candidate id, including merged aliases, to its subsection.

    A typed omission carries a candidate id but not a candidate type, and an
    exact-duplicate merge folds alias candidate ids into one canonical
    candidate. Both are resolved here so an omission is always rendered in
    the subsection that matches the evidence it stands in for.
    """
    kinds = {}
    for candidate in selection.candidates:
        kind = "image" if hasattr(candidate, "reference") else "code"
        kinds[candidate.candidate_id] = kind
        for alias in getattr(candidate, "alias_candidate_ids", ()):
            kinds[alias] = kind
    return kinds


def _subsection(title: str, exhibit_blocks: list, omission_blocks: list) -> list:
    if not exhibit_blocks and not omission_blocks:
        return []
    lines = ["### {0}".format(title), ""]
    for block in exhibit_blocks + omission_blocks:
        lines.extend(block)
        lines.append("")
    return lines


# --- Public API --------------------------------------------------------------


def render_dossier(
    *,
    decision_summary,
    claim_lines,
    conflicts_and_unknowns,
    review_map,
    selection,
) -> str:
    """Render one dossier as Markdown.

    `decision_summary` is prose; `claim_lines`, `conflicts_and_unknowns`,
    and `review_map` are sequences of already-drafted lines. `selection` is
    the `ExhibitSelection` whose included exhibits and typed omissions are
    nested inside the evidence ledger.
    """
    kinds = _candidate_kinds(selection)
    image_omissions = []
    code_omissions = []
    for omission in selection.omissions:
        block = _omission_block(omission)
        if kinds.get(omission.candidate_id) == "code":
            code_omissions.append(block)
        else:
            image_omissions.append(block)

    lines = ["## {0}".format(DOSSIER_SECTIONS_DEFAULT[0]), ""]
    summary = _scan_text("decision summary", decision_summary).strip()
    if summary:
        lines.extend([summary, ""])

    lines.extend(["## {0}".format(DOSSIER_SECTIONS_DEFAULT[1]), ""])
    for claim_line in claim_lines or ():
        lines.append("- {0}".format(_one_line("claim line", claim_line)))
    if claim_lines:
        lines.append("")
    lines.extend(["Evidence delivery: {0}".format(selection.delivery_status), ""])
    lines.extend(
        _subsection(
            IMAGE_SUBSECTION,
            [_image_block(exhibit) for exhibit in selection.images],
            image_omissions,
        )
    )
    lines.extend(
        _subsection(
            CODE_SUBSECTION,
            [_code_block(exhibit) for exhibit in selection.code_excerpts],
            code_omissions,
        )
    )

    lines.extend(["## {0}".format(DOSSIER_SECTIONS_DEFAULT[2]), ""])
    for entry in conflicts_and_unknowns or ():
        lines.append("- {0}".format(_one_line("conflict or unknown", entry)))
    if conflicts_and_unknowns:
        lines.append("")

    lines.extend(["## {0}".format(DOSSIER_SECTIONS_DEFAULT[3]), ""])
    for entry in review_map or ():
        lines.append("- {0}".format(_one_line("review map entry", entry)))

    return _collapse(lines)


def _collapse(lines) -> str:
    """Tidy the dossier's own blank lines, and nothing inside a fence.

    Collapsing consecutive blanks keeps the assembled sections readable
    whatever combination of them a caller supplies. But the lines inside a
    fence are not the renderer's prose — they are the excerpt, split on
    newlines and quoted verbatim. Two consecutive blank lines there are part
    of the evidence, and silently removing one is a mutation of the exhibit
    performed by a cosmetic pass. Fenced regions are therefore copied
    through untouched.

    The open fence is matched by its exact marker rather than a `startswith`
    test, because `_fence_for` deliberately lengthens the fence when the
    excerpt itself contains backticks — so a `` ``` `` *inside* a `` ```` ``
    fence is excerpt content, not the closing delimiter.
    """
    result = []
    open_fence = None
    for line in lines:
        if open_fence is None:
            marker = _fence_marker(line)
            if marker is not None:
                open_fence = marker
                result.append(line)
                continue
            if line == "" and (not result or result[-1] == ""):
                continue
        elif line.strip() == open_fence:
            open_fence = None
        result.append(line)
    while result and result[-1] == "":
        result.pop()
    return "\n".join(result) + "\n"


def _fence_marker(line: str) -> object:
    """The backtick run opening a fence, or `None` when the line is not one."""
    if not line.startswith("```"):
        return None
    return line[: len(line) - len(line.lstrip("`"))]
