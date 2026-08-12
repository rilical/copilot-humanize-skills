#!/usr/bin/env python3
"""Fail-closed mechanical checks for issue and pull-request draft files.

The validator reports only configured detector results. A PASS does not prove
that a draft is true, private, complete, or safe.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import html
import json
import math
import os
import re
import stat
import sys
import unicodedata
import urllib.parse
from typing import Iterable


POLICY_KEYS = {
    "policy_version",
    "forbidden_names",
    "identifier_labels",
    "max_file_bytes",
}
REQUIRED_CONTEXT_KEYS = (
    "schema_version",
    "object_type",
    "profile",
    "title",
    "summary",
    "claims",
    "sources",
    "unknowns",
    "privacy_review",
)
OPTIONAL_CONTEXT_KEYS = {"tests", "risk", "rollout"}
EVIDENCE_CONTEXT_KEYS = ("evidence_inventory", "evidence_exhibits")
CONTEXT_SCHEMA_VERSIONS = (1, 2)
EVIDENCE_INVENTORY_KEYS = {"images", "code_excerpts"}
EVIDENCE_EXHIBIT_KEYS = {
    "candidates",
    "images",
    "code_excerpts",
    "omissions",
    "delivery_status",
}
CLAIM_STATUSES = {
    "observed",
    "verified",
    "reported",
    "inferred",
    "expected",
    "unknown",
    "refuted",
}
MAX_POLICY_BYTES = 1048576
MAX_CONTEXT_DEPTH = 12
MAX_CONTEXT_LIST_ITEMS = 1000
MAX_CONTEXT_STRING_CHARS = 100000

EXHIBIT_REVIEW_CATEGORIES = {
    "exhibit_code_assignment_review",
    # A dossier that was never supplied means check #13 never ran. Reporting
    # that as a clean pass makes an unrun check indistinguishable from a
    # passed one, so the omission is surfaced — as REVIEW, because the
    # dossier may legitimately not exist yet.
    "exhibit_dossier_missing",
}
# Every other exhibit finding is a coverage or integrity defect: the package
# claims to account for its evidence and demonstrably does not. A defect a
# human has to decide about is not the same as a defect a human has to fix,
# so only the code assignment match is routed to REVIEW.
EXHIBIT_BLOCK_CATEGORIES = {
    "exhibit_package_shape",
    "exhibit_inventory_reconciliation",
    "exhibit_candidate_coverage",
    "exhibit_alias_resolution",
    "exhibit_duplicate_id",
    "exhibit_source_reference",
    "exhibit_claim_reference",
    "exhibit_exhibit_type",
    "exhibit_image_reference",
    "exhibit_image_fields",
    "exhibit_image_privacy",
    "exhibit_locator_provenance",
    "exhibit_code_fields",
    "exhibit_code_privacy",
    "exhibit_omission_reason",
    "exhibit_omission_semantics",
    "exhibit_delivery_status",
    "exhibit_dossier_structure",
}
UNKNOWN_EXHIBIT_CATEGORY = "exhibit_package_shape"

BLOCK_CATEGORIES = {
    "authorization_header",
    "aws_access_key",
    "forbidden_name",
    "github_token",
    "private_key",
    "sensitive_assignment",
    "sensitive_query_parameter",
    "structured_identifier",
    "url_userinfo",
} | EXHIBIT_BLOCK_CATEGORIES
REVIEW_CATEGORIES = {"high_entropy", "proper_name"} | EXHIBIT_REVIEW_CATEGORIES
ERROR_CATEGORIES = {
    "argument_error",
    "context_limits",
    "context_parser",
    "context_runtime",
    "context_schema",
    "file_error",
    "policy_error",
    "scanner_error",
}

PRIVATE_KEY_RE = re.compile(
    # The BEGIN marker alone is the leak: by the time an END line arrives the
    # key material has already been published, and a truncated paste that
    # keeps only the opening line is the common accidental shape. The key
    # type is left open because new ones keep being minted, and `PGP PRIVATE
    # KEY BLOCK` carries a trailing word the old alternation could not reach.
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----",
    re.IGNORECASE,
)
GITHUB_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"
)
# The exhibit runtime's scanner has blocked AWS access key IDs since the
# start; this validator — the last gate before a draft is published — did
# not, so a key that reached a body outside the exhibit pipeline was caught
# only by the generic entropy heuristic, which merely asks for review.
AWS_ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA|AIDA|AROA|ANPA|ANVA)[0-9A-Z]{16}\b")
AUTHORIZATION_KEY_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?P<q>[\"'`]?)authorization(?P=q)[ \t]*\]?[ \t]*[:=,][ \t]*",
    re.IGNORECASE,
)
AUTHORIZATION_SCHEMES = frozenset(
    {
        "basic",
        "bearer",
        "digest",
        "token",
        "negotiate",
        "ntlm",
        "hoba",
        "mutual",
        "oauth",
        "apikey",
        "signature",
        "gssapi",
        "aws4-hmac-sha256",
    }
)
AUTHORIZATION_PROSE_WORDS = {
    "authentication",
    "documentation",
    "docs",
    "details",
    "example",
    "examples",
    "format",
    "header",
    "headers",
    "token",
    "value",
    "values",
    # An ordinary Ruby keyword argument is `authorization: nil`, and calling
    # that a leaked credential makes the validator unusable on Ruby.
    "nil",
    "null",
    "none",
    "undefined",
    "empty",
    "unset",
    "true",
    "false",
    "required",
    "optional",
    "missing",
    "absent",
    "present",
    "type",
    "types",
    "code",
    "error",
    "params",
    "param",
}
IDENTIFIER_CHAIN_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z")
PLAIN_WORD_RE = re.compile(r"\A[A-Za-z_]+\Z")
MASKED_VALUE_RE = re.compile(r"\A[*x\u2022]{6,}\Z")
QUOTE_CHARACTERS = "\"'`"
SENSITIVE_ASSIGNMENT_RE = re.compile(
    # The name may carry qualifying components on either side: a secret is
    # nearly always written down under a qualified name, and there is no
    # word boundary inside `AWS_SECRET_ACCESS_KEY`, so a `\b` anchor never
    # saw the most common way to spell this leak. The leading qualifier is a
    # lookbehind rather than a repeated group because `(?:[A-Za-z0-9]+[_-])*`
    # nests `+` inside `*` and backtracks catastrophically.
    r"(?<![A-Za-z0-9])(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key)"
    r"(?:[_-][A-Za-z0-9]+)*[`'\"]?\s*[:=]\s*[`'\"]?[^\s`'\"]+",
    re.IGNORECASE,
)
URL_USERINFO_RE = re.compile(
    r"\b[a-z][a-z0-9+.-]*://[^/\s@]+@",
    re.IGNORECASE,
)
SENSITIVE_QUERY_RE = re.compile(
    r"[?&](?:api[_-]?key|access[_-]?token|token|secret|password|auth)"
    r"=[^&#\s]+",
    re.IGNORECASE,
)
PROPER_NAME_RE = re.compile(
    r"\b(?:customer|tenant|organization|business|account|enterprise|org)"
    r"_?name\b\s*[:=]\s*[`'\"]?"
    r"(?:[A-Z][A-Za-z'-]{2,})(?:\s+[A-Z][A-Za-z'-]{2,}){1,5}",
)
HIGH_ENTROPY_CANDIDATE_RE = re.compile(r"\b[A-Za-z0-9_-]{24,}\b")
HEX_DIGEST_RE = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")
UUID_RE = (
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-"
    r"[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"
)
OPAQUE_RE = r"(?=[A-Za-z0-9._:-]{8,}\b)(?=[A-Za-z0-9._:-]*\d)[A-Za-z0-9][A-Za-z0-9._:-]{7,}"
VALUE_RE = rf"(?:\d{{3,}}|{UUID_RE}|{OPAQUE_RE})"
SEPARATORS_RE = r"[\s:=#`'\"*]*"


class ValidationError(Exception):
    """An input, policy, parser, or scanner failure."""

    def __init__(self, category: str, file_label: str):
        super().__init__(category)
        self.category = category
        self.file_label = file_label


@dataclass(frozen=True)
class Policy:
    policy_version: int
    forbidden_names: tuple[str, ...]
    identifier_labels: tuple[str, ...]
    max_file_bytes: int


@dataclass(frozen=True)
class Finding:
    category: str
    file: str
    line: int
    # A finding that cannot say *which* exhibit failed is not actionable.
    # `subject` is the exhibit, candidate, or omission identifier, which the
    # exhibit runtime has already proved scan-clean and length-bounded; it
    # is never a value the author supplied. `detail` is fixed, generated
    # prose from a closed set, never an echo of the offending content.
    subject: str = ""
    detail: str = ""


def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_regular_file(path: str, max_bytes: int, label: str) -> bytes:
    """Read one regular-file handle without following symlinks."""
    try:
        before = os.lstat(path)
    except OSError as exc:
        raise ValidationError("file_error", label) from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise ValidationError("file_error", label)

    flags = os.O_RDONLY
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ValidationError("file_error", label) from exc

    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            raise ValidationError("file_error", label)
        if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValidationError("file_error", label)
        if opened.st_size > max_bytes:
            raise ValidationError("file_error", label)

        chunks: list[bytes] = []
        remaining = max_bytes + 1
        while remaining:
            chunk = os.read(descriptor, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        if len(data) > max_bytes:
            raise ValidationError("file_error", label)
    except OSError as exc:
        raise ValidationError("file_error", label) from exc
    finally:
        os.close(descriptor)

    try:
        data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValidationError("file_error", label) from exc
    return data


def _parse_json(data: bytes, category: str, file_label: str) -> object:
    try:
        text = data.decode("utf-8", errors="strict")
        return json.loads(text, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValidationError(category, file_label) from exc


def load_policy(path: str) -> Policy:
    raw = read_regular_file(path, MAX_POLICY_BYTES, "policy")
    data = _parse_json(raw, "policy_error", "policy")
    if not isinstance(data, dict) or set(data) != POLICY_KEYS:
        raise ValidationError("policy_error", "policy")

    version = data.get("policy_version")
    names = data.get("forbidden_names")
    labels = data.get("identifier_labels")
    max_bytes = data.get("max_file_bytes")
    if version != 1 or isinstance(version, bool):
        raise ValidationError("policy_error", "policy")
    if (
        not isinstance(names, list)
        or any(not isinstance(item, str) or not item for item in names)
        or not isinstance(labels, list)
        or not labels
        or any(not isinstance(item, str) or not item for item in labels)
        or not isinstance(max_bytes, int)
        or isinstance(max_bytes, bool)
        or max_bytes <= 0
    ):
        raise ValidationError("policy_error", "policy")
    return Policy(version, tuple(names), tuple(labels), max_bytes)


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _finding_matches(
    category: str,
    label: str,
    text: str,
    pattern: re.Pattern[str],
) -> Iterable[Finding]:
    for match in pattern.finditer(text):
        yield Finding(category, label, _line_number(text, match.start()))


def _comparison_views(text: str) -> dict[str, str]:
    return {
        "raw": text,
        "html": html.unescape(text),
        "nfkc": unicodedata.normalize("NFKC", text),
        "no_ignorables": "".join(
            character
            for character in text
            if unicodedata.category(character) != "Cf"
        ),
        "percent_once": urllib.parse.unquote(text),
    }


def _name_pattern(name: str) -> re.Pattern[str]:
    escaped = re.escape(name)
    prefix = r"(?<!\w)" if name[:1].isalnum() else ""
    suffix = r"(?!\w)" if name[-1:].isalnum() else ""
    return re.compile(prefix + escaped + suffix, re.IGNORECASE)


def _identifier_pattern(labels: tuple[str, ...]) -> re.Pattern[str]:
    alternatives = "|".join(
        sorted((re.escape(label) for label in labels), key=len, reverse=True)
    )
    return re.compile(
        rf"(?<!\w)(?:{alternatives})(?!\w){SEPARATORS_RE}{VALUE_RE}",
        re.IGNORECASE,
    )


def _entropy(value: str) -> float:
    counts = Counter(value)
    length = len(value)
    return -sum(
        (count / length) * math.log2(count / length) for count in counts.values()
    )


def _looks_high_entropy(value: str) -> bool:
    if HEX_DIGEST_RE.fullmatch(value):
        return False
    if not (
        any(character.islower() for character in value)
        and any(character.isupper() for character in value)
        and any(character.isdigit() for character in value)
    ):
        return False
    return _entropy(value) >= 4.0


def _looks_like_authorization_credential(value: str) -> bool:
    value = value.strip()
    if not value:
        return False
    # `authorization: :bearer` in Ruby names a symbol, not a credential.
    if value.startswith(":"):
        return False

    parts = value.split()
    first = parts[0].lower().rstrip(":")
    if first in AUTHORIZATION_SCHEMES:
        remainder = value[len(parts[0]):].strip().strip(QUOTE_CHARACTERS)
        # A Digest header is a comma-separated parameter list, so the
        # credential is not the second whitespace-delimited token.
        return len(remainder) >= 4

    if len(parts) != 1:
        # Without a scheme, several words are prose or an expression.
        return False

    token = parts[0].strip(QUOTE_CHARACTERS).rstrip(".,;:!?)]}")
    if not token:
        return False
    if MASKED_VALUE_RE.match(token):
        return True
    if token.lower() in AUTHORIZATION_PROSE_WORDS:
        return False
    # `authorization: request.headers.authorization` forwards a value; it
    # does not contain one, however long the chain gets. A bare word is
    # prose only while it stays word-length — an alphabetic run of 16 or
    # more characters is credential-shaped, not English.
    if IDENTIFIER_CHAIN_RE.match(token):
        return False
    if PLAIN_WORD_RE.match(token) and len(token) < 16:
        return False
    return len(token) >= 16


def _authorization_values(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(offset, value)`` for every authorization key in ``text``."""
    for match in AUTHORIZATION_KEY_RE.finditer(text):
        start = match.end()
        if start >= len(text):
            continue
        opening = text[start]
        if opening in QUOTE_CHARACTERS:
            closing = text.find(opening, start + 1)
            newline = text.find("\n", start + 1)
            if closing == -1 or (newline != -1 and newline < closing):
                continue
            yield match.start(), text[start + 1:closing]
            continue
        end = text.find("\n", start)
        yield match.start(), text[start:] if end == -1 else text[start:end]


def _authorization_findings(label: str, text: str) -> Iterable[Finding]:
    for offset, value in _authorization_values(text):
        if _looks_like_authorization_credential(value):
            yield Finding(
                "authorization_header",
                label,
                _line_number(text, offset),
            )


def validate_bytes(label: str, data: bytes, policy: Policy) -> list[Finding]:
    if len(data) > policy.max_file_bytes:
        raise ValidationError("file_error", label)
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValidationError("file_error", label) from exc

    findings: list[Finding] = []
    identifier_pattern = _identifier_pattern(policy.identifier_labels)
    detector_patterns = (
        ("structured_identifier", identifier_pattern),
        ("private_key", PRIVATE_KEY_RE),
        ("github_token", GITHUB_TOKEN_RE),
        ("aws_access_key", AWS_ACCESS_KEY_RE),
        ("sensitive_assignment", SENSITIVE_ASSIGNMENT_RE),
        ("url_userinfo", URL_USERINFO_RE),
        ("sensitive_query_parameter", SENSITIVE_QUERY_RE),
        ("proper_name", PROPER_NAME_RE),
    )

    for view in _comparison_views(text).values():
        for name in policy.forbidden_names:
            findings.extend(
                _finding_matches("forbidden_name", label, view, _name_pattern(name))
            )
        findings.extend(_authorization_findings(label, view))
        for category, pattern in detector_patterns:
            findings.extend(_finding_matches(category, label, view, pattern))
        for match in HIGH_ENTROPY_CANDIDATE_RE.finditer(view):
            if _looks_high_entropy(match.group(0)):
                findings.append(
                    Finding("high_entropy", label, _line_number(view, match.start()))
                )

    unique = {
        (finding.category, finding.file, finding.line): finding
        for finding in findings
    }
    return sorted(
        unique.values(),
        key=lambda finding: (finding.file, finding.line, finding.category),
    )


def _context_limit_findings(
    value: object,
    *,
    depth: int = 0,
) -> list[Finding]:
    if depth > MAX_CONTEXT_DEPTH:
        return [Finding("context_limits", "context", 1)]
    if isinstance(value, str) and len(value) > MAX_CONTEXT_STRING_CHARS:
        return [Finding("context_limits", "context", 1)]
    if isinstance(value, list):
        if len(value) > MAX_CONTEXT_LIST_ITEMS:
            return [Finding("context_limits", "context", 1)]
        for item in value:
            finding = _context_limit_findings(item, depth=depth + 1)
            if finding:
                return finding
    elif isinstance(value, dict):
        if len(value) > MAX_CONTEXT_LIST_ITEMS:
            return [Finding("context_limits", "context", 1)]
        for key, item in value.items():
            finding = _context_limit_findings(key, depth=depth + 1)
            if finding:
                return finding
            finding = _context_limit_findings(item, depth=depth + 1)
            if finding:
                return finding
    return []


def load_exhibit_validation():
    """Import the humanize runtime's exhibit validator.

    Kept as a module-level function so the failure is a normal exception a
    caller can turn into an ERROR. A v2 context asserts evidence coverage;
    if the validator that proves that assertion cannot be loaded, the only
    honest answer is that nothing was checked.
    """
    runtime = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        ".github",
        "skill-runtime",
        "humanize",
    )
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from humanize_common import validation

    return validation


def _evidence_shape_is_valid(data: dict) -> bool:
    """Check only the outer v2 shape; the runtime proves everything deeper."""
    inventory = data.get("evidence_inventory")
    package = data.get("evidence_exhibits")
    if not isinstance(inventory, dict) or set(inventory) != EVIDENCE_INVENTORY_KEYS:
        return False
    if any(not isinstance(inventory[key], list) for key in EVIDENCE_INVENTORY_KEYS):
        return False
    if not isinstance(package, dict) or set(package) != EVIDENCE_EXHIBIT_KEYS:
        return False
    for key in ("candidates", "images", "code_excerpts", "omissions"):
        if not isinstance(package[key], list):
            return False
    return isinstance(package["delivery_status"], str)


def _identifiers_are_unique(items: object, key: str) -> bool:
    if not isinstance(items, list):
        return False
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            return False
        value = item.get(key)
        if not isinstance(value, str) or not value or value in seen:
            return False
        seen.add(value)
    return True


def _exhibit_findings(data: dict, dossier: str | None = None) -> list[Finding]:
    """Reconcile the exhibit package against the raw inventory."""
    try:
        validation = load_exhibit_validation()
    except Exception:
        return [Finding("context_runtime", "context", 1)]

    try:
        results = validation.validate_exhibit_context(
            data["evidence_inventory"],
            data["evidence_exhibits"],
            [source["source_id"] for source in data["sources"]],
            [claim["claim_id"] for claim in data["claims"]],
            dossier=dossier,
        )
    except Exception:
        return [Finding("scanner_error", "context", 1)]

    findings: list[Finding] = []
    for result in results:
        category = "exhibit_{0}".format(result.category)
        if category not in EXHIBIT_BLOCK_CATEGORIES | EXHIBIT_REVIEW_CATEGORIES:
            category = UNKNOWN_EXHIBIT_CATEGORY
        finding = Finding(
            category,
            "context",
            1,
            _safe_finding_text(getattr(result, "subject", "")),
            _safe_finding_text(getattr(result, "detail", "")),
        )
        if finding not in findings:
            findings.append(finding)
    # Check #13 only runs when a dossier is handed over. Without one it was
    # skipped in silence, so a package validated without `--dossier`
    # reported exactly what a package with a checked dossier reported — an
    # unrun check was indistinguishable from a passed one. This is raised
    # here rather than inside `validate_exhibit_context` because it is a
    # fact about how this command was invoked, not about the package: the
    # runtime function takes `dossier` as an optional argument and its other
    # callers are not making a user-facing choice by omitting it. REVIEW
    # rather than BLOCK, because the dossier may not exist yet.
    if dossier is None:
        findings.append(
            Finding(
                "exhibit_dossier_missing",
                "context",
                1,
                "",
                "no dossier was supplied, so the dossier structure check did not run",
            )
        )
    return findings


def _safe_finding_text(value: object) -> str:
    """Pass through the runtime's own safe text, and nothing that is not.

    `validation` guarantees a finding's `subject` and `detail` are scan-clean
    and bounded before it hands them over, so this is a belt-and-braces
    check on the boundary between two modules rather than the primary
    defence. Anything unexpected is dropped rather than reported.
    """
    if not isinstance(value, str) or len(value) > 200:
        return ""
    return value


def validate_context(
    data: object, expected_kind: str, dossier: str | None = None
) -> list[Finding]:
    limits = _context_limit_findings(data)
    if limits:
        return limits

    invalid = False
    if not isinstance(data, dict):
        invalid = True
    else:
        keys = set(data)
        if any(key not in data for key in REQUIRED_CONTEXT_KEYS):
            invalid = True
        if (
            keys
            - set(REQUIRED_CONTEXT_KEYS)
            - OPTIONAL_CONTEXT_KEYS
            - set(EVIDENCE_CONTEXT_KEYS)
        ):
            invalid = True
        if data.get("schema_version") not in CONTEXT_SCHEMA_VERSIONS or isinstance(
            data.get("schema_version"), bool
        ):
            invalid = True
        if data.get("object_type") != expected_kind:
            invalid = True
        for key in ("profile", "title", "summary"):
            if not isinstance(data.get(key), str) or not data.get(key):
                invalid = True
        for key in ("claims", "sources", "unknowns"):
            if not isinstance(data.get(key), list):
                invalid = True
        if not isinstance(data.get("privacy_review"), (dict, str)):
            invalid = True

        claims = data.get("claims")
        if isinstance(claims, list):
            for claim in claims:
                if (
                    not isinstance(claim, dict)
                    or claim.get("status") not in CLAIM_STATUSES
                ):
                    invalid = True

        if "tests" in data:
            tests = data["tests"]
            if not isinstance(tests, list):
                invalid = True
            else:
                for test in tests:
                    if not isinstance(test, dict) or set(test) != {
                        "command",
                        "status",
                    }:
                        invalid = True
                        continue
                    if any(
                        not isinstance(test[field], str) or not test[field]
                        for field in ("command", "status")
                    ):
                        invalid = True

        # Version 1 says nothing about screenshots or excerpts, so it may
        # not carry the collections that would imply a coverage claim.
        # Version 2 does make that claim, and has to carry the raw
        # inventory the claim is checked against plus the stable claim and
        # source identifiers every exhibit points back to.
        if data.get("schema_version") == 1:
            if any(key in keys for key in EVIDENCE_CONTEXT_KEYS):
                invalid = True
        elif data.get("schema_version") == 2:
            if any(key not in keys for key in EVIDENCE_CONTEXT_KEYS):
                invalid = True
            elif not _evidence_shape_is_valid(data):
                invalid = True
            if not _identifiers_are_unique(data.get("claims"), "claim_id"):
                invalid = True
            if not _identifiers_are_unique(data.get("sources"), "source_id"):
                invalid = True

    if invalid:
        return [Finding("context_schema", "context", 1)]

    if data.get("schema_version") == 2:
        return _exhibit_findings(data, dossier)

    return []


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValidationError("argument_error", "arguments")


def _parser() -> JsonArgumentParser:
    parser = JsonArgumentParser(add_help=True)
    parser.add_argument("--kind", choices=("issue", "pr"), required=True)
    parser.add_argument("--title-file", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--context")
    # The rendered dossier is a separate artifact from `--body`: the body is
    # the concise human summary, the dossier is where exhibits live. Without
    # it, `validate_exhibit_context` skips its structure check entirely, so
    # the gate existed in the runtime and never ran in production.
    parser.add_argument("--dossier")
    return parser


def _finding_payload(finding: Finding) -> dict[str, object]:
    """Serialize one finding, adding identifying keys only when they carry a value.

    A finding is a diagnostic, and a diagnostic that echoes supplied text is a
    leak channel. The base payload is therefore a fixed, value-free triple, and
    the tests assert that exact key set — so any new key is a deliberate,
    reviewed addition rather than something that drifted in. `subject` and
    `detail` are that deliberate addition: they name *which* exhibit failed,
    are drawn only from scan-checked runtime identifiers (never from supplied
    content), and appear only on the findings that actually have one. Emitting
    empty strings everywhere would defeat the guard for no benefit.
    """

    payload: dict[str, object] = {
        "category": finding.category,
        "file": finding.file,
        "line": finding.line,
    }
    if finding.subject:
        payload["subject"] = finding.subject
    if finding.detail:
        payload["detail"] = finding.detail
    return payload


def _report(status: str, findings: list[Finding]) -> None:
    payload = {
        "status": status,
        "findings": [_finding_payload(finding) for finding in findings],
    }
    print(json.dumps(payload, indent=2))


def run(arguments: list[str] | None = None) -> int:
    findings: list[Finding] = []
    try:
        args = _parser().parse_args(arguments)
        policy = load_policy(args.policy)
        title = read_regular_file(args.title_file, policy.max_file_bytes, "title")
        body = read_regular_file(args.body, policy.max_file_bytes, "body")
        findings.extend(validate_bytes("title", title, policy))
        findings.extend(validate_bytes("body", body, policy))

        dossier = None
        if args.dossier:
            dossier_raw = read_regular_file(args.dossier, policy.max_file_bytes, "dossier")
            findings.extend(validate_bytes("dossier", dossier_raw, policy))
            try:
                dossier = dossier_raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("file_error", "dossier") from exc

        if args.context:
            context_raw = read_regular_file(
                args.context,
                policy.max_file_bytes,
                "context",
            )
            context_data = _parse_json(
                context_raw,
                "context_parser",
                "context",
            )
            findings.extend(validate_context(context_data, args.kind, dossier))
            findings.extend(validate_bytes("context", context_raw, policy))
    except ValidationError as exc:
        _report("ERROR", [Finding(exc.category, exc.file_label, 1)])
        return 2
    except Exception:
        _report("ERROR", [Finding("scanner_error", "validator", 1)])
        return 2

    if any(finding.category in ERROR_CATEGORIES for finding in findings):
        status, exit_code = "ERROR", 2
    elif any(finding.category in BLOCK_CATEGORIES for finding in findings):
        status, exit_code = "BLOCK", 1
    elif any(finding.category in REVIEW_CATEGORIES for finding in findings):
        status, exit_code = "REVIEW", 1
    else:
        status, exit_code = "PASS", 0
    _report(status, findings)
    return exit_code


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
