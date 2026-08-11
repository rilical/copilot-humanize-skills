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
        "github_schema_unexpected",
        "nwo_unavailable",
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


PROTECTED_PATTERNS = (
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    # The prefixed-token pattern above only matches the *value* of a live GitHub
    # token. CI logs commonly print the env var assignment itself instead (for
    # example `GITHUB_TOKEN=***` from a masked secret echo), which carries no
    # `ghp_`-style prefix at all but is exactly as sensitive, so it is caught here
    # under the same "github_token" category rather than left to fall through to
    # the generic `sensitive_assignment` bucket.
    ("github_token", re.compile(r"(?i)\bgithub_token\s*[:=]\s*\S+")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("authorization_header", re.compile(r"(?i)\bauthorization\s*:\s*\S+")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("url_userinfo", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/@]+:[^\s/@]+@")),
    ("sensitive_assignment", re.compile(
        r"(?i)\b(?:secret|password|passwd|api[_-]?key|access[_-]?token|client[_-]?secret)"
        r"\s*[:=]\s*\S+"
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
