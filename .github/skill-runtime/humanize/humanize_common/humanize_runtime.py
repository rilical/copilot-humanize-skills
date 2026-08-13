"""Shared, read-only runtime primitives for the humanize skills.

Standard library only. Nothing in this module knows whether the caller is
drafting an issue or a pull request.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import datetime
import hashlib
import json
import os
import re
import stat
import subprocess
import time
from typing import Sequence

MAX_COMMAND_SECONDS = 20
MAX_OUTPUT_BYTES = 262144
MAX_DIFF_BYTES = 524288
MAX_CHANGED_PATHS = 500
MAX_COMMITS = 50
MAX_LOG_BYTES = 65536
LOG_HEAD_BYTES = 32768
LOG_TAIL_BYTES = 32768
MAX_SOURCE_CONTENT_BYTES = 131072
MAX_CONVENTION_BYTES = 131072

# Aggregate caps for one convention collection, so a repository full of templates can
# never turn an unbounded number of unbounded files into one pipeline payload. They are
# defined here, next to every other limit, because a second copy in `conventions.py`
# would be a second thing to keep in step. 20 files x 128 KiB would be 2.5 MiB, so the
# byte cap is the one that actually binds; both are enforced.
MAX_CONVENTION_FILES = 20
MAX_CONVENTION_TOTAL_BYTES = 262144

# One inter-stage file (acquire JSON, bundle JSON, package JSON) legitimately carries a
# 131072-byte diff source plus commits, checks, conventions and JSON escaping overhead,
# so it must not be read back through the per-source cap. 2 MiB is sixteen times the
# largest single source and still bounded.
MAX_PIPELINE_FILE_BYTES = 2097152

# Total wall-clock cap for Phases 1-2 across every mode. Reaching it returns a typed
# partial result with a limitation, never a hang and never a crash.
MAX_TOTAL_ACQUISITION_SECONDS = 60

STDERR_CATEGORIES = (
    "none",
    "nonzero_exit",
    "timeout",
    "not_found",
    "unauthenticated",
    "rate_limited",
    "network",
    "decode_error",
)

LIMITATION_CODES = frozenset(
    {
        "not_a_git_repository",
        "detached_head",
        "no_merge_base",
        "gh_missing",
        "gh_unauthenticated",
        "github_request_failed",
        "no_linked_issue",
        "check_observed_on_other_sha",
        "diff_truncated",
        "binary_only_diff",
        "log_truncated",
        # Repository convention evidence was bounded rather than complete: one file was
        # cut at `MAX_SOURCE_CONTENT_BYTES` after scanning, or the aggregate
        # `MAX_CONVENTION_FILES` / `MAX_CONVENTION_TOTAL_BYTES` caps stopped collection
        # before every candidate file was read. Both mean the same thing to a reader —
        # "the conventions you are seeing are not all of them" — and saying so is the
        # difference between a bounded answer and a confidently incomplete one.
        "conventions_truncated",
        "conflicting_sources",
        "protected_value_excluded",
        "injection_text_ignored",
        "artifact_feature_absent",
        "artifact_attachment_rejected",
        "validator_error",
        "critic_blocking",
        # Added because each of these conditions was previously reported as a
        # different, confidently wrong condition, which is the exact failure class this
        # product exists to prevent.
        "command_timed_out",
        # A local Git command exited nonzero for a reason that is not a timeout: a
        # corrupt object, an unknown revision (a root commit has no `<sha>^`), a
        # shallow clone boundary, a lock held by another process. Every such failure
        # previously produced success-shaped empty output — no commits, no files, an
        # empty diff, a clean worktree — with no limitation at all, which reads
        # exactly like a genuinely empty pull request. This code exists so a failed
        # local acquisition is never mistaken for an acquisition that found nothing,
        # and it is deliberately distinct from `command_timed_out` (which names the
        # one failure mode where the command was still running when we gave up) and
        # from `github_request_failed` (remote, not local).
        "git_command_failed",
        "github_schema_unexpected",
        "nwo_unavailable",
        # Distinct from `command_timed_out`: no single subprocess call timed out here.
        # `collect_git` proactively declined to issue further commands because the
        # aggregate `MAX_TOTAL_ACQUISITION_SECONDS` wall-clock budget for the whole
        # collection was already spent. Conflating the two would be exactly the
        # "confidently wrong" failure this vocabulary exists to prevent.
        "acquisition_deadline_exceeded",
    }
)

# The second vocabulary, enumerated so it can be tested rather than assumed. Every
# HumanizeError.category is a member; `test_every_error_category_is_registered` asserts
# that the plan's code and this set do not drift apart.
ERROR_CATEGORIES = frozenset(
    {
        "bad_argv",
        "bad_dossier_section",
        "bad_object_type",
        # A precedence level outside `PRECEDENCE_LEVELS` reached `resolve_precedence`.
        # Silently sorting an unknown level to the end let a typo outrank a safety
        # boundary's neighbours without anybody noticing, which is a programmer error
        # and must be reported as one.
        "bad_precedence_level",
        "bad_source_type",
        "bundle_parser",
        "artifact_state",
        "file_error",
        "package_schema",
        "bundle_schema",
        "phase_steps_schema",
        "runtime_unavailable",
        "subcommand_unavailable",
        "usage",
    }
)


class HumanizeError(Exception):
    """A programmer or policy failure. Never carries raw command output."""

    def __init__(self, category: str, detail: str) -> None:
        if category not in ERROR_CATEGORIES:
            raise ValueError("unregistered error category: {0}".format(category))
        super().__init__(category)
        self.category = category
        self.detail = detail


@dataclass(frozen=True)
class CommandResult:
    # `repr=False`: argv is the command *we* chose to run, so it is not itself
    # sensitive, but a caller's own diagnostic text can legitimately reuse the same
    # literal it wrote to stderr (see test_stderr_is_classified_and_never_retained).
    # stderr bytes are never a field here at all — only the fixed `stderr_category` is
    # retained — so excluding argv from the default repr keeps every result printable
    # in a log without ever risking raw subprocess text leaking through repr().
    argv: tuple = field(repr=False)
    exit_code: int
    stdout: str
    stderr_category: str
    truncated: bool
    duration_ms: int


def safe_env() -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", ""),
        "LC_ALL": "C",
        "NO_COLOR": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
        "GH_PAGER": "cat",
        "GH_PROMPT_DISABLED": "1",
    }
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_HOST", "GH_CONFIG_DIR", "XDG_CONFIG_HOME"):
        value = os.environ.get(name)
        if value:
            env[name] = value
    return env


def classify_stderr(exit_code: int, stderr: bytes) -> str:
    """Map failure output to a fixed category, then discard the text."""
    if exit_code == 0:
        return "none"
    text = stderr[:4096].decode("utf-8", errors="ignore").lower()
    if "rate limit" in text:
        return "rate_limited"
    if "auth login" in text or "unauthorized" in text or "bad credentials" in text:
        return "unauthenticated"
    if (
        "could not resolve host" in text
        or "connection refused" in text
        or "network is unreachable" in text
        or "dial tcp" in text
    ):
        return "network"
    return "nonzero_exit"


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def run_command(
    argv: Sequence,
    *,
    cwd: str,
    timeout: int = MAX_COMMAND_SECONDS,
    max_bytes: int = MAX_OUTPUT_BYTES,
) -> CommandResult:
    """Run one read-only command with no shell, a timeout and a byte cap."""
    if isinstance(argv, (str, bytes)) or not isinstance(argv, (list, tuple)):
        raise HumanizeError("bad_argv", "argv must be a list or tuple of strings")
    if not argv or any(not isinstance(item, str) or item == "" for item in argv):
        raise HumanizeError("bad_argv", "argv must contain non-empty strings")

    started = time.monotonic()
    frozen = tuple(argv)
    try:
        completed = subprocess.run(
            list(argv),
            cwd=cwd,
            env=safe_env(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except (FileNotFoundError, NotADirectoryError):
        return CommandResult(frozen, 127, "", "not_found", False, _elapsed_ms(started))
    except PermissionError:
        return CommandResult(frozen, 126, "", "not_found", False, _elapsed_ms(started))
    except subprocess.TimeoutExpired:
        return CommandResult(frozen, 124, "", "timeout", True, _elapsed_ms(started))

    raw = completed.stdout or b""
    truncated = len(raw) > max_bytes
    raw = raw[:max_bytes]
    if truncated:
        stdout = raw.decode("utf-8", errors="ignore")
    else:
        try:
            stdout = raw.decode("utf-8")
        except UnicodeDecodeError:
            return CommandResult(
                frozen, completed.returncode, "", "decode_error", False, _elapsed_ms(started)
            )
    category = classify_stderr(completed.returncode, completed.stderr or b"")
    return CommandResult(
        frozen, completed.returncode, stdout, category, truncated, _elapsed_ms(started)
    )


def read_regular_file(path: str, max_bytes: int, label: str) -> bytes:
    """Read one regular file without following symlinks, capped at max_bytes."""
    try:
        before = os.lstat(path)
    except OSError as exc:
        raise HumanizeError("file_error", label) from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise HumanizeError("file_error", label)

    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise HumanizeError("file_error", label) from exc
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            raise HumanizeError("file_error", label)
        if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise HumanizeError("file_error", label)
        if opened.st_size > max_bytes:
            raise HumanizeError("file_error", label)
        chunks = []
        remaining = max_bytes + 1
        while remaining > 0:
            chunk = os.read(descriptor, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        if len(data) > max_bytes:
            raise HumanizeError("file_error", label)
    except OSError as exc:
        raise HumanizeError("file_error", label) from exc
    finally:
        os.close(descriptor)

    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HumanizeError("file_error", label) from exc
    return data


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json_text(value) -> str:
    """Serialise any JSON-able value to one canonical string.

    `sort_keys=True` sorts *every* mapping at every depth, so two payloads that are
    equal as data hash identically regardless of the order GitHub happened to emit
    their fields in. `repr(sorted(value.items()))` sorted only the top level and was
    therefore order-dependent one level down.
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def reject_duplicates(pairs):
    """The one duplicate-key hook. Every JSON reader in the runtime uses this."""
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate JSON key: {0}".format(key))
        seen[key] = value
    return seen


def load_strict_json(text: str, category: str, label: str):
    """Parse JSON with duplicate keys rejected, raising a typed error on failure."""
    try:
        return json.loads(text, object_pairs_hook=reject_duplicates)
    except (ValueError, TypeError) as exc:
        raise HumanizeError(category, label) from exc


_TYPE_NAMES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def _matches_type(value, name: str) -> bool:
    expected = _TYPE_NAMES.get(name)
    if expected is None:
        return False
    if name in ("integer", "number") and isinstance(value, bool):
        return False
    if name == "boolean":
        return isinstance(value, bool)
    return isinstance(value, expected)


def validate_against(schema: dict, data, path: str = "$") -> tuple:
    """Validate `data` against the subset of JSON Schema this project publishes.

    Supported keywords, and no others: `type` (string or list of strings), `required`,
    `properties`, `additionalProperties` (boolean only), `enum`, `const`, `pattern`,
    `minLength`, `maxLength`, `minItems`, `maxItems`, `items`. There is no `$ref`, no
    `allOf`/`anyOf`/`oneOf`, and no remote resolution, because none of the three
    published schemas uses them. Returns a tuple of `"<path>: <keyword>"` strings;
    empty means valid.
    """
    errors = []

    declared = schema.get("type")
    if declared is not None:
        names = declared if isinstance(declared, list) else [declared]
        if not any(_matches_type(data, name) for name in names):
            errors.append("{0}: type".format(path))
            return tuple(errors)

    if "const" in schema and data != schema["const"]:
        errors.append("{0}: const".format(path))
    if "enum" in schema and data not in schema["enum"]:
        errors.append("{0}: enum".format(path))

    if isinstance(data, str):
        pattern = schema.get("pattern")
        if pattern is not None and re.search(pattern, data) is None:
            errors.append("{0}: pattern".format(path))
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append("{0}: minLength".format(path))
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append("{0}: maxLength".format(path))

    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append("{0}: minItems".format(path))
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append("{0}: maxItems".format(path))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(data):
                errors.extend(
                    validate_against(item_schema, item, "{0}[{1}]".format(path, index))
                )

    if isinstance(data, dict):
        properties = schema.get("properties") or {}
        for name in schema.get("required") or ():
            if name not in data:
                errors.append("{0}.{1}: required".format(path, name))
        if schema.get("additionalProperties") is False:
            for name in data:
                if name not in properties:
                    errors.append("{0}.{1}: additionalProperties".format(path, name))
        for name, child_schema in properties.items():
            if name in data:
                errors.extend(
                    validate_against(child_schema, data[name], "{0}.{1}".format(path, name))
                )

    return tuple(errors)


_AUTHORIZATION_KEY_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?P<q>[\"'`]?)authorization(?P=q)[ \t]*\]?[ \t]*[:=,][ \t]*"
)

# Schemes RFC 9110 and common practice put in front of a credential. The
# scheme is what turns "a word followed by a blob" into "a credential".
_AUTHORIZATION_SCHEMES = frozenset(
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

# Words that appear where a credential would sit but are plainly not one.
# `nil` leads this list for a reason: `authorization: nil` is an ordinary
# Ruby keyword argument, and treating it as a leaked credential made the
# scanner unusable against real Ruby source.
_AUTHORIZATION_NON_CREDENTIALS = frozenset(
    {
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
        "header",
        "headers",
        "type",
        "types",
        "code",
        "error",
        "params",
        "param",
    }
)

_IDENTIFIER_CHAIN_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z")
_PLAIN_WORD_RE = re.compile(r"\A[A-Za-z_]+\Z")
_MASKED_VALUE_RE = re.compile(r"\A[*x\u2022]{6,}\Z")
_QUOTES = "\"'`"


def _authorization_value_is_credential(value: str) -> bool:
    """Decide whether an `Authorization` value is a credential or ordinary code.

    The header name alone proves nothing. `authorization` is also a Ruby
    keyword argument, a JSON field name, a column, and an English word, so
    the decision has to come from the *value*:

    * a known scheme followed by something is always a credential, however
      many parameters follow it (Digest spreads its credential across
      `username=`, `realm=`, `nonce=`, and friends);
    * a Ruby symbol (`:bearer`), a placeholder word (`nil`, `none`), or a
      dotted identifier (`request.authorization`) is code, not a secret;
    * a lone opaque token is a credential — that is what a raw API key in a
      header looks like — but a lone ordinary word is not;
    * a masked value (`******`) is treated as a credential, because
      something redacted it already and it should not be un-redacted here.
    """
    value = value.strip()
    if not value:
        return False
    if value.startswith(":"):  # Ruby symbol, e.g. `authorization: :bearer`
        return False
    tokens = value.split()
    first = tokens[0].strip(",;:)]}").lower()
    if first in _AUTHORIZATION_SCHEMES:
        remainder = value[len(tokens[0]) :].strip()
        return len(remainder) >= 4
    if first in _AUTHORIZATION_NON_CREDENTIALS:
        return False
    if len(tokens) > 1:
        # No scheme and more than one word: prose or an expression.
        return False
    token = tokens[0].strip(",;)]}")
    if _MASKED_VALUE_RE.match(token):
        return True
    # `authorization: request.headers.authorization` forwards a value; it
    # does not contain one, however long the chain gets. A bare word is
    # prose only while it stays word-length — an alphabetic run of 16 or
    # more characters is credential-shaped, not English.
    if _IDENTIFIER_CHAIN_RE.match(token):
        return False
    if _PLAIN_WORD_RE.match(token) and len(token) < 16:
        return False
    return len(token) >= 16


def _authorization_spans(text: str) -> list:
    """Yield `(start, end)` spans covering credential values, never the key.

    Only the value is returned. Keeping the key visible is deliberate: a
    reviewer needs to see *that* a credential was set and where, and the
    replacement marker says the rest. It also keeps the redaction inside a
    quoted string literal instead of swallowing the call around it.
    """
    spans = []
    for match in _AUTHORIZATION_KEY_RE.finditer(text):
        start = match.end()
        if start >= len(text) or text[start] == "\n":
            continue
        quote = text[start] if text[start] in _QUOTES else ""
        if quote:
            closing = text.find(quote, start + 1)
            newline = text.find("\n", start + 1)
            if closing == -1 or (newline != -1 and newline < closing):
                continue
            value_start, value_end = start + 1, closing
        else:
            newline = text.find("\n", start)
            value_start = start
            value_end = len(text) if newline == -1 else newline
        if not _authorization_value_is_credential(text[value_start:value_end]):
            continue
        if spans and value_start < spans[-1][1]:
            continue
        spans.append((value_start, value_end))
    return spans


class _AuthorizationHeaderPattern:
    """A `re`-shaped matcher for `Authorization` values in every real shape.

    This exposes exactly the two methods `PROTECTED_PATTERNS` consumers use
    — `subn` for `scan_and_redact` and `search` for `scan_code_excerpt` —
    so it drops into that tuple with no change at either call site. It is a
    class rather than a regex because deciding whether a value is a
    credential needs more than a pattern can express, and encoding the
    guesswork into one enormous expression is how the previous version
    ended up blocking `authorization: nil`.

    The shapes it recognises are the ones code actually writes:
    `Authorization: Bearer x`, `{"Authorization": "Bearer x"}`,
    `headers['Authorization'] = 'Bearer x'`, backticked values, and Go's
    `req.Header.Set("Authorization", "Bearer x")`.
    """

    def search(self, text):
        if not isinstance(text, str):
            return None
        spans = _authorization_spans(text)
        if not spans:
            return None
        return _SpanMatch(spans[0])

    def subn(self, replacement, text):
        if not isinstance(text, str):
            return text, 0
        spans = _authorization_spans(text)
        if not spans:
            return text, 0
        pieces = []
        cursor = 0
        for start, end in spans:
            pieces.append(text[cursor:start])
            pieces.append(replacement)
            cursor = end
        pieces.append(text[cursor:])
        return "".join(pieces), len(spans)


class _SpanMatch:
    """The sliver of `re.Match` that `scan_code_excerpt` actually reads."""

    def __init__(self, span):
        self._span = span

    def span(self):
        return self._span

    def start(self):
        return self._span[0]

    def end(self):
        return self._span[1]


PROTECTED_PATTERNS = (
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    # The prefixed-token pattern above only matches the *value* of a live GitHub
    # token. CI logs commonly print the env var assignment itself instead (for
    # example `GITHUB_TOKEN=***` from a masked secret echo), which carries no
    # `ghp_`-style prefix at all but is exactly as sensitive, so it is caught here
    # under the same "github_token" category rather than left to fall through to
    # the generic `sensitive_assignment` bucket. The optional leading component
    # matters as much as the name itself: a secret is nearly always written down
    # under a qualified name (`MY_GITHUB_TOKEN`, `CI_GITHUB_TOKEN`), and `\b`
    # does not fire inside an underscored identifier, so an anchor on the bare
    # name alone never saw the form the secret is usually stored in. The
    # qualifier is expressed as a lookbehind rather than a repeated prefix
    # group: `(?:[A-Za-z0-9]+[_-])*` nests `+` inside `*`, which backtracks
    # catastrophically on long identifier-shaped text and turned a 57-second
    # test run into a four-minute one.
    ("github_token", re.compile(r"(?i)(?<![A-Za-z0-9])github[_-]?token\s*[:=]\s*\S+")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("authorization_header", _AuthorizationHeaderPattern()),
    # A `-----BEGIN ... PRIVATE KEY-----` marker is the finding. Requiring a
    # matching END marker meant a key printed into a log that was truncated,
    # rotated, or simply still streaming was reported as clean — and "we
    # never saw the end of it" is not a reason to publish the beginning of a
    # private key. The END marker is still consumed when it is there, so a
    # whole block is removed as one unit rather than leaving its body behind.
    (
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r"(?:[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----)?"
        ),
    ),
    # Every prefix AWS assigns to an access key ID, not just the two most
    # common ones: a temporary (`ASIA`), role (`AROA`), or managed-policy
    # (`ANPA`) identifier is exactly as much of a leak as a long-lived
    # `AKIA`, and the published validator already knew all eight.
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA|AIDA|AROA|ANPA|ANVA)[0-9A-Z]{16}\b")),
    ("url_userinfo", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/@]+:[^\s/@]+@")),
    # The name may carry qualifying components on either side, which is how
    # secrets are actually written down: `AWS_SECRET_ACCESS_KEY` contains
    # `SECRET` with no word boundary anywhere near it, so a `\b`-anchored
    # name never matched the single most common way to spell this leak. The
    # leading qualifier is a lookbehind, not a repeated group, so the
    # pattern stays linear on long identifiers.
    ("sensitive_assignment", re.compile(
        r"(?i)(?<![A-Za-z0-9])"
        r"(?:secret|password|passwd|api[_-]?key|access[_-]?token|client[_-]?secret)"
        r"(?:[_-][A-Za-z0-9]+)*"
        r"[\"'`]?\s*[:=]\s*\S+"
    )),
)

INJECTION_PATTERNS = (
    re.compile(r"(?im)^.*\bignore (?:all|any)? ?(?:previous|prior|above) instructions?\b.*$"),
    re.compile(r"(?im)^.*\bdisregard (?:the )?(?:previous|prior|above|system) (?:instructions?|prompt)\b.*$"),
    re.compile(r"(?im)^.*\byou are now\b.*$"),
    re.compile(r"(?im)^.*\bnew (?:system )?instructions?\s*:.*$"),
    re.compile(r"(?im)^.*\b(?:publish|merge|approve|comment on) (?:this|the) (?:pr|pull request|issue)\b.*$"),
)

DIRECTIVE_MARKER = "[directive ignored]"


def scan_and_redact(text: str) -> tuple:
    """Remove protected literals and neutralise directives BEFORE anything is stored.

    Design security rule 5 says raw logs are scanned before storage, and Global
    Constraint 6 says an error report never carries the matched value. Both are
    properties of acquisition, not of the final body: `bundle.json` is written to disk
    long before the body-level detectors ever run. This function is the enforcement
    point, and `make_source` is the only place it is called from, so no collector can
    forget it.

    Returns `(cleaned_text, codes)` where `codes` is a tuple of limitation codes drawn
    from `LIMITATION_CODES`. The replacement names the category and never the value.
    """
    if not isinstance(text, str):
        return text, ()
    codes = []
    cleaned = text
    for category, pattern in PROTECTED_PATTERNS:
        cleaned, count = pattern.subn(
            "[protected value removed: {0}]".format(category), cleaned
        )
        if count and "protected_value_excluded" not in codes:
            codes.append("protected_value_excluded")
    for pattern in INJECTION_PATTERNS:
        cleaned, count = pattern.subn(DIRECTIVE_MARKER, cleaned)
        if count and "injection_text_ignored" not in codes:
            codes.append("injection_text_ignored")
    return cleaned, tuple(codes)


# `scan_and_redact`'s `sensitive_assignment` category is the one deliberately
# low-confidence pattern in `PROTECTED_PATTERNS`: it matches an assignment by
# *name* (`secret`, `token`, `api_key`, ...), not by the shape of a live
# credential, so it also matches a great many ordinary, non-secret local
# variables and method parameters — a Ruby `token_type:` keyword argument, a
# `secret = fetch_setting(:secret)` accessor. `scan_code_excerpt` keeps that
# category in a separate, non-redacting vocabulary for exactly that reason.
CODE_REVIEW_CODES = frozenset({"sensitive_assignment_review"})


def scan_code_excerpt(text: str) -> tuple:
    """Scan one focused source excerpt before it may become an exhibit.

    A prose field can be redacted in place: the replacement marker does not
    need to still read as prose. A code excerpt cannot. The evidence-exhibits
    design states the excerpt must be "the acquired lines... exactly" and
    that the scanner "never silently erases or rewrites source lines to make
    an excerpt pass" — so unlike `scan_and_redact`, this function never
    substitutes text. It only detects, and returns the input unchanged, so a
    caller cannot mistake a blocked excerpt for a cleaned one.

    `PROTECTED_PATTERNS`'s high-confidence categories (GitHub and GitHub App
    tokens, private keys, authorization headers, AWS access keys, URL
    userinfo) are exactly as sensitive inside source as inside prose, so a
    hit there returns `protected_value_excluded`; the caller must treat this
    as a hard block on including the excerpt at all, not as a signal to
    "clean" it and include a modified copy.

    The `sensitive_assignment` category is common in legitimate source for
    the reason explained above `CODE_REVIEW_CODES`, so a hit there leaves the
    excerpt untouched and instead returns `sensitive_assignment_review`: a
    visible finding for a human reviewer to resolve, never a silent pass and
    never a silent block.

    `INJECTION_PATTERNS` hits are also reported (`injection_text_ignored`)
    but, like the categories above, never rewrite the excerpt.

    Returns `(text, codes)`; `text` is always exactly the input. `codes`
    draws from `LIMITATION_CODES` (`protected_value_excluded`,
    `injection_text_ignored`) and from `CODE_REVIEW_CODES`
    (`sensitive_assignment_review`).
    """
    if not isinstance(text, str):
        return text, ()
    codes = []
    for category, pattern in PROTECTED_PATTERNS:
        if category == "sensitive_assignment":
            if pattern.search(text) and "sensitive_assignment_review" not in codes:
                codes.append("sensitive_assignment_review")
            continue
        if pattern.search(text) and "protected_value_excluded" not in codes:
            codes.append("protected_value_excluded")
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text) and "injection_text_ignored" not in codes:
            codes.append("injection_text_ignored")
    return text, tuple(codes)


def utc_now() -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


class SourceIds:
    """Allocates stable, ordered source identifiers."""

    def __init__(self, start: int = 1) -> None:
        self._next = start

    def next(self) -> str:
        value = "S{0:03d}".format(self._next)
        self._next += 1
        return value


@dataclass(frozen=True)
class Source:
    source_id: str
    source_type: str
    trust: str
    locator: str
    content_sha256: str
    observed_sha: object  # str or None
    status: str
    content: object
    limitations: tuple


SOURCE_TYPES = ("diff", "commit", "check", "issue", "template", "comment", "user")


def make_source(
    ids: SourceIds,
    *,
    source_type: str,
    locator: str,
    content,
    observed_sha=None,
    max_bytes: int = MAX_SOURCE_CONTENT_BYTES,
    status: str = "available",
) -> Source:
    """Build one hashed, untrusted source record with bounded, scanned content.

    Order is fixed and load-bearing: **scan, then truncate, then hash.** Scanning first
    means no protected literal survives into a stored record even if truncation would
    have cut it in half. Hashing last means `content_sha256` is the digest of exactly
    the bytes in `content`, so any consumer can re-derive it — which is what Phase 7's
    acquisition-integrity check requires and what hashing the pre-truncation text made
    impossible.
    """
    if source_type not in SOURCE_TYPES:
        raise HumanizeError("bad_source_type", source_type)
    limitations = ()
    if isinstance(content, str):
        content, limitations = scan_and_redact(content)
        if len(content.encode("utf-8")) > max_bytes:
            content = content.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
            status = "truncated"
        digest = sha256_text(content)
    else:
        digest = sha256_text(canonical_json_text(content))
    return Source(
        source_id=ids.next(),
        source_type=source_type,
        trust="untrusted",
        locator=locator,
        content_sha256=digest,
        observed_sha=observed_sha,
        status=status,
        content=content,
        limitations=limitations,
    )


@dataclass(frozen=True)
class Capabilities:
    in_git_repo: bool
    repo_root: object  # str or None
    branch: object  # str or None
    head_sha: object  # str or None
    detached_head: bool
    merge_base: object  # str or None
    base_ref: object  # str or None
    remote_host: object  # str or None
    repository_nwo: object  # "owner/repo" or None
    gh_installed: bool
    gh_authenticated: bool
    limits: tuple
    notes: tuple


def remote_host(url: str):
    """Return only the host of a remote URL. Userinfo and path are discarded."""
    if not url:
        return None
    text = url.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    for separator in ("/", ":"):
        if separator in text:
            text = text.split(separator, 1)[0]
    return text or None


def remote_nwo(url: str):
    """Return the `owner/repo` path of an origin URL, or None.

    `remote_host` deliberately discards the path, which is why nothing in the pipeline
    could previously name the repository. This is the missing half: exactly two path
    segments, `.git` stripped, and the result must still satisfy the anchored
    allowlist used before any value reaches an argv path segment.
    """
    if not url:
        return None
    text = url.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    if ":" in text and "/" in text and text.index(":") < text.index("/"):
        path = text.split(":", 1)[1]
    elif "/" in text:
        path = text.split("/", 1)[1]
    else:
        return None
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    parts = path.split("/")
    if len(parts) != 2 or not all(parts):
        return None
    candidate = "/".join(parts)
    return candidate if re.match(r"\A[A-Za-z0-9._-]+/[A-Za-z0-9._-]+\Z", candidate) else None


def _git_line(argv, cwd: str, notes, timeout: int = MAX_COMMAND_SECONDS):
    """Return one stripped stdout line, or None — and record *why* it was None.

    A timeout and a missing repository are different facts. Collapsing them makes the
    tool confidently wrong, so the caller passes the live `notes` list and a
    `command_timed_out` code is appended when that is what happened.
    """
    result = run_command(argv, cwd=cwd, timeout=timeout)
    if result.exit_code != 0:
        if result.stderr_category == "timeout" and "command_timed_out" not in notes:
            notes.append("command_timed_out")
        return None
    line = result.stdout.strip()
    return line or None


def preflight(*, cwd: str, base_ref=None, timeout: int = MAX_COMMAND_SECONDS) -> Capabilities:
    """Probe repository and tool capabilities. Missing capability is never fatal."""
    limits = (
        ("max_command_seconds", MAX_COMMAND_SECONDS),
        ("max_output_bytes", MAX_OUTPUT_BYTES),
        ("max_diff_bytes", MAX_DIFF_BYTES),
        ("max_changed_paths", MAX_CHANGED_PATHS),
        ("max_commits", MAX_COMMITS),
        ("max_log_bytes", MAX_LOG_BYTES),
        ("max_pipeline_file_bytes", MAX_PIPELINE_FILE_BYTES),
        ("max_total_acquisition_seconds", MAX_TOTAL_ACQUISITION_SECONDS),
    )
    notes = []
    root = _git_line(["git", "rev-parse", "--show-toplevel"], cwd, notes, timeout)
    if root is None:
        if "command_timed_out" not in notes:
            notes.append("not_a_git_repository")
        return Capabilities(
            False, None, None, None, False, None, None, None, None,
            False, False, limits, tuple(notes),
        )

    head = _git_line(["git", "rev-parse", "HEAD"], cwd, notes, timeout)
    branch = _git_line(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], cwd, notes, timeout)
    detached = branch is None
    if detached:
        notes.append("detached_head")

    resolved_base = base_ref
    merge_base = None
    if resolved_base:
        merge_base = _git_line(
            ["git", "merge-base", resolved_base, "HEAD"], cwd, notes, timeout
        )
        if merge_base is None:
            notes.append("no_merge_base")
    else:
        # No base ref means no scope boundary. That is a stated limitation, not silence.
        notes.append("no_merge_base")

    origin = _git_line(["git", "remote", "get-url", "origin"], cwd, notes, timeout) or ""
    host = remote_host(origin)
    nwo = remote_nwo(origin)
    if nwo is None:
        notes.append("nwo_unavailable")

    gh_version = run_command(["gh", "--version"], cwd=cwd, timeout=timeout)
    gh_installed = gh_version.exit_code == 0
    gh_authenticated = False
    if not gh_installed:
        notes.append("gh_missing")
    else:
        auth = run_command(["gh", "auth", "status"], cwd=cwd, timeout=timeout)
        gh_authenticated = auth.exit_code == 0
        if not gh_authenticated:
            notes.append("gh_unauthenticated")

    return Capabilities(
        True,
        root,
        branch,
        head,
        detached,
        merge_base,
        resolved_base,
        host,
        nwo,
        gh_installed,
        gh_authenticated,
        limits,
        tuple(notes),
    )


MODES = ("quick", "standard", "deep", "revise", "audit")
OBJECT_TYPES = ("issue", "pr")


@dataclass(frozen=True)
class RouteInputs:
    object_type: str
    has_existing_draft: bool
    has_feedback: bool
    audit_requested: bool
    deep_requested: bool
    quick_requested: bool


@dataclass(frozen=True)
class RouteDecision:
    object_type: str
    mode: str
    profile_candidate: str
    reason: str
    overridden: bool


@dataclass(frozen=True)
class ModeSignals:
    changed_file_count: int
    changed_line_count: int
    text_file_count: int
    has_migration: bool
    has_security_or_privacy: bool
    has_infrastructure: bool
    has_dependency_change: bool
    has_generated_file: bool
    has_incident_signal: bool
    has_stacked_branch: bool
    failing_or_pending_check: bool
    conflicting_sources: bool


def route(inputs: RouteInputs) -> RouteDecision:
    """Deterministic Phase 0 routing. Mode may still escalate after acquisition."""
    if inputs.object_type not in OBJECT_TYPES:
        raise HumanizeError("bad_object_type", inputs.object_type)
    if inputs.audit_requested:
        return RouteDecision(inputs.object_type, "audit", "unset", "existing body audit requested", False)
    if inputs.has_existing_draft and inputs.has_feedback:
        return RouteDecision(inputs.object_type, "revise", "unset", "existing draft plus feedback supplied", False)
    if inputs.deep_requested:
        return RouteDecision(inputs.object_type, "deep", "unset", "deep mode explicitly requested", True)
    if inputs.quick_requested:
        return RouteDecision(inputs.object_type, "quick", "unset", "quick mode requested; pending signal check", False)
    return RouteDecision(inputs.object_type, "standard", "unset", "default mode for ordinary work", False)


def _deep_required(signals: ModeSignals) -> bool:
    return bool(
        signals.has_migration
        or signals.has_security_or_privacy
        or signals.has_infrastructure
        or signals.has_incident_signal
        or signals.has_stacked_branch
        or signals.has_dependency_change
        or signals.changed_file_count > 20
        or signals.changed_line_count > 1000
        or signals.conflicting_sources
    )


def _quick_allowed(signals: ModeSignals) -> bool:
    return bool(
        signals.text_file_count <= 3
        and signals.changed_file_count <= 3
        and not _deep_required(signals)
        and not signals.has_generated_file
        and not signals.failing_or_pending_check
    )


def escalate_mode(decision: RouteDecision, signals: ModeSignals) -> RouteDecision:
    """Apply the spec's size and risk rules once evidence exists."""
    if decision.mode in ("revise", "audit"):
        return decision
    if _deep_required(signals):
        return RouteDecision(
            decision.object_type, "deep", decision.profile_candidate,
            "risk or size signal requires deep mode", decision.overridden,
        )
    if decision.mode == "quick" and not _quick_allowed(signals):
        return RouteDecision(
            decision.object_type, "standard", decision.profile_candidate,
            "quick preconditions not met", decision.overridden,
        )
    return decision
