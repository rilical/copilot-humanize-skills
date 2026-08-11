"""Checked-in repository conventions. Their content stays untrusted.

Three rules hold everywhere in this module, and every other design choice follows
from them:

1. **Nothing is parsed from raw file bytes.** A file becomes a `Source` first, which
   means it has been scanned, redacted and bounded by `make_source`, and only the
   resulting `source.content` is ever parsed. A protected literal or an injected
   directive therefore cannot reach a `required_heading`, a CODEOWNERS owner, or any
   other structured field, because by the time parsing happens it is already gone.
2. **No path is followed.** Every directory component below the repository root is
   `lstat`-ed and refused if it is a symlink, and every candidate is checked for
   containment inside the root. The repository root itself is trusted input (on macOS
   it is routinely reached through `/var -> private/var`, so resolving it would be
   wrong), but nothing below it is.
3. **Bounded, and honest about it.** Per file, per file count and per total byte
   budget. Whenever a bound bites, `conventions_truncated` is recorded rather than a
   quietly shorter answer.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import re
import stat

from humanize_common.humanize_runtime import (
    MAX_CONVENTION_BYTES,
    MAX_CONVENTION_FILES,
    MAX_CONVENTION_TOTAL_BYTES,
    OBJECT_TYPES,
    HumanizeError,
    SourceIds,
    make_source,
    read_regular_file,
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
KEY_RE = re.compile(r"^([A-Za-z0-9_.\-]+):(?:\s+(.*))?$")
FORM_SUFFIXES = (".yml", ".yaml")
MARKDOWN_SUFFIXES = (".md", ".markdown")

# Locations GitHub itself searches, in the order this module honours. The first
# location that holds anything at all wins outright, so a repository that carries a
# template in two places gets one deterministic answer instead of a merged one.
TEMPLATE_DIRECTORIES = ("", ".github", "docs")
# GitHub documents `.github` as taking priority over the root and the root over
# `docs/` for CODEOWNERS, and only the highest-priority file is in effect.
CODEOWNERS_DIRECTORIES = (".github", "", "docs")
CONTRIBUTING_DIRECTORIES = (".github", "", "docs")

PR_TEMPLATE_FILES = ("pull_request_template.md", "pull_request_template.markdown")
PR_TEMPLATE_DIRECTORY = "pull_request_template"
ISSUE_TEMPLATE_FILES = ("issue_template.md", "issue_template.markdown")
ISSUE_TEMPLATE_DIRECTORY = "issue_template"
CONTRIBUTING_FILES = ("contributing.md", "contributing.markdown")
CODEOWNERS_FILES = ("codeowners",)
COPILOT_INSTRUCTION_FILES = ("copilot-instructions.md",)
# `config.yml` configures the template chooser; it is not a template and has no labels.
ISSUE_FORM_EXCLUDED = ("config.yml", "config.yaml")

PRECEDENCE_LEVELS = (
    "user_instruction",
    "repository_policy",
    "skill_contract",
    "profile_guidance",
    "craft_guidance",
)


@dataclass(frozen=True)
class Convention:
    kind: str
    path: str  # repository-relative, POSIX separators
    required_headings: tuple
    content_sha256: str
    trust: str
    status: str
    entries: tuple  # CODEOWNERS (pattern, owners) pairs; empty for every other kind


@dataclass(frozen=True)
class ConventionSet:
    repo_root: str
    conventions: tuple
    required_headings: tuple
    sources: tuple
    limitations: tuple


def parse_markdown_headings(text: str) -> tuple:
    headings = []
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            headings.append("{0} {1}".format(match.group(1), match.group(2)))
    return tuple(headings)


def _split_key(content: str) -> tuple:
    match = KEY_RE.match(content)
    if not match:
        return None, ""
    return match.group(1), (match.group(2) or "").strip()


def _is_block_scalar(value: str) -> bool:
    """True for `|`, `>`, `|-`, `>+`, `|2` and friends: prose, not structure."""
    return bool(value) and value[0] in "|>"


def _skip_block(lines, index: int, key_indent: int) -> int:
    """Advance past every line that belongs to a block scalar opened at `key_indent`."""
    while index < len(lines):
        line = lines[index]
        if line.strip() and (len(line) - len(line.lstrip(" "))) <= key_indent:
            break
        index += 1
    return index


def _scalar_value(value: str) -> str:
    """One plain scalar, quotes removed and trailing comment dropped.

    A quoted value ends at its closing quote, so `label: "Quoted: colon"  # note`
    reads as `Quoted: colon` rather than keeping the quotes or losing the colon. An
    unterminated quote is not a value this parser is willing to guess at, so it
    returns nothing and the label is skipped.
    """
    text = value.strip()
    if text and text[0] in "\"'":
        quote = text[0]
        end = text.find(quote, 1)
        return text[1:end].strip() if end > 0 else ""
    comment = text.find(" #")
    if comment >= 0:
        text = text[:comment]
    return text.strip()


def parse_issue_form(text: str) -> tuple:
    """Extract `body[*].attributes.label` values from a GitHub issue form.

    A narrow indentation state machine, standard library only. It reads a label only
    when the line is a direct child of an `attributes:` mapping that is itself a direct
    child of a `body:` list item. Block scalars (`|`, `>`) are skipped whole, so prose
    that happens to contain `label: something` is text, not structure — which is the
    difference between reading a form and being written to by one. Tabs in indentation
    make the file unparseable by YAML's own rules, so the whole file is refused rather
    than guessed at, and the caller degrades with `status="unavailable"`.
    """
    lines = text.splitlines()
    labels = []
    in_body = False
    item_indent = None
    in_attributes = False
    attrs_child_indent = None

    index = 0
    while index < len(lines):
        raw = lines[index]
        index += 1
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if "\t" in raw[:indent + 1]:
            return ()

        if indent == 0:
            in_attributes = False
            attrs_child_indent = None
            item_indent = None
            key, value = _split_key(stripped)
            in_body = key == "body" and value == ""
            if key is not None and _is_block_scalar(value):
                index = _skip_block(lines, index, indent)
            continue

        if not in_body:
            continue

        if stripped == "-" or stripped.startswith("- "):
            inner = stripped[1:]
            item_indent = indent + 1 + (len(inner) - len(inner.lstrip(" ")))
            in_attributes = False
            attrs_child_indent = None
            key, value = _split_key(inner.strip())
            if key == "attributes" and value == "":
                in_attributes = True
            elif key is not None and _is_block_scalar(value):
                index = _skip_block(lines, index, item_indent)
            continue

        if item_indent is None or indent < item_indent:
            in_attributes = False
            attrs_child_indent = None
            continue

        key, value = _split_key(stripped)
        if key is None:
            continue

        if indent == item_indent:
            in_attributes = key == "attributes" and value == ""
            attrs_child_indent = None
            if not in_attributes and _is_block_scalar(value):
                index = _skip_block(lines, index, indent)
            continue

        if not in_attributes:
            if _is_block_scalar(value):
                index = _skip_block(lines, index, indent)
            continue

        if attrs_child_indent is None:
            attrs_child_indent = indent
        if _is_block_scalar(value):
            index = _skip_block(lines, index, indent)
            continue
        if indent != attrs_child_indent:
            continue
        if key == "label":
            label = _scalar_value(value)
            if label:
                labels.append("## {0}".format(label))

    return tuple(labels)


# GitHub handles are 1-39 characters of alphanumerics and hyphens and may not start or
# end with a hyphen; team slugs allow dots and underscores after the org handle.
_HANDLE = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
OWNER_USER_RE = re.compile(r"\A@{0}\Z".format(_HANDLE))
OWNER_TEAM_RE = re.compile(r"\A@{0}/[A-Za-z0-9][A-Za-z0-9._-]{{0,99}}\Z".format(_HANDLE))
OWNER_EMAIL_RE = re.compile(
    r"\A[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+\Z"
)


def _is_owner(token: str) -> bool:
    """Only a GitHub handle, a team handle or an email address names a person.

    Everything else — a bare word, a sentence fragment, an injected directive, the
    `[protected value removed: ...]` marker a scan leaves behind — is not an owner and
    is dropped. Inventing a reviewer out of prose is the one mistake this whole feature
    exists to avoid.
    """
    if len(token) > 320:
        return False
    if token.startswith("@"):
        return bool(OWNER_USER_RE.match(token) or OWNER_TEAM_RE.match(token))
    return bool(OWNER_EMAIL_RE.match(token))


def parse_codeowners(text: str) -> tuple:
    """Parse `(pattern, owners)` pairs, keeping only lines that name real owners.

    Comments start at `#` anywhere on the line, including inline after owners. A line
    whose owner tokens are all rejected is dropped whole rather than kept with an empty
    owner list, because a pattern with nobody behind it is not a fact worth carrying.
    Patterns using syntax GitHub documents as unsupported in CODEOWNERS — `!` negation
    and `[ ]` character ranges — are dropped too, which also discards the
    `[protected value removed: ...]` marker a scan can leave where a pattern used to be.
    """
    entries = []
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        pattern = parts[0]
        if pattern.startswith("@") or len(pattern) > 1024:
            continue
        if any(character in pattern for character in "![]"):
            continue
        owners = tuple(token for token in parts[1:] if _is_owner(token))
        if owners:
            entries.append((pattern, owners))
    return tuple(entries)


def _pattern_regex(core: str) -> str:
    """Translate the supported CODEOWNERS glob subset into a regular expression.

    Supported, and nothing else: `*` (any run of characters that does not cross `/`),
    `**` (any run, `/` included, and `/**/` also spans zero directories so
    `src/**/test_*.py` covers `src/test_x.py`), `?` (one character that is not `/`),
    and literal text. There is no character class, no negation (`!`) and no escape
    handling, because this is a suggestion engine, not gitignore: a pattern this does
    not understand simply does not match, and a missing suggestion beats a wrong one.
    """
    out = []
    index = 0
    while index < len(core):
        char = core[index]
        if char == "/" and core.startswith("/**/", index):
            out.append("/(?:.*/)?")
            index += 4
            continue
        if char == "*":
            if core.startswith("**", index):
                out.append(".*")
                index += 2
                continue
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(char))
        index += 1
    return "".join(out)


def _codeowners_matches(pattern: str, path: str) -> bool:
    """Match one CODEOWNERS pattern against one repository-relative path.

    Follows the shape GitHub documents, including the parts where it differs from
    gitignore: a pattern containing a non-trailing `/` (or a leading one) is anchored
    at the repository root, anything else matches at any depth, a trailing `/` matches
    the contents of a directory, and `*` never crosses a path separator. A pattern
    whose final segment is a literal name also owns that directory's contents
    (`apps` and `apps/` both own `apps/a/b.py`), while a final segment containing a
    wildcard does not — which is exactly GitHub's own `docs/*` example: "any file in
    the docs directory in the root of your repository, but not in subdirectories".
    """
    if not isinstance(pattern, str) or not isinstance(path, str):
        return False
    candidate = path.strip().lstrip("/")
    rule = pattern.strip()
    if not candidate or not rule:
        return False
    directory_only = rule.endswith("/")
    core = rule.strip("/")
    if not core:
        return rule.startswith("/")
    anchored = rule.startswith("/") or "/" in rule.rstrip("/")
    last_segment = core.rsplit("/", 1)[-1]
    body = _pattern_regex(core)
    if directory_only:
        tail = "/.*"
    elif "*" in last_segment or "?" in last_segment:
        tail = ""
    else:
        tail = "(?:/.*)?"
    prefix = "" if anchored else "(?:|.*/)"
    try:
        return re.match(r"\A{0}{1}{2}\Z".format(prefix, body, tail), candidate) is not None
    except re.error:  # pragma: no cover - defensive; _pattern_regex escapes everything
        return False


def codeowner_suggestions(convention_set: ConventionSet, *, changed_paths: tuple) -> tuple:
    """Derive owner *suggestions* from CODEOWNERS, with explicit provenance.

    This is the only thing CODEOWNERS supports: a suggestion. It is not a statement
    that anybody was asked to review, and it is never merged into
    `github.requested_reviewers`, which records only what GitHub actually reported.
    Every record carries `provenance="suggested_by_codeowners"`, the pattern and path
    that matched, and `destination="dossier"`, so no consumer can promote it into the
    human body by accident.

    Resolution follows GitHub: the **last** matching entry in the file wins for a
    given path, so an early broad rule does not add owners a later specific rule
    deliberately replaced. A `truncated` CODEOWNERS is still read, because a bounded
    set of real owners beats none, but "last match wins" then means last match in the
    part that was read — which is why the collection surfaces `conventions_truncated`
    rather than presenting a bounded answer as a complete one.
    """
    records = []
    for convention in convention_set.conventions:
        if convention.kind != "codeowners" or convention.status == "unavailable":
            continue
        for path in changed_paths:
            winner = None
            for pattern, owners in convention.entries:
                if _codeowners_matches(pattern, path):
                    winner = (pattern, owners)
            if winner is None:
                continue
            pattern, owners = winner
            for owner in owners:
                record = {
                    "owner": owner,
                    "matched_pattern": pattern,
                    "matched_path": path,
                    "provenance": "suggested_by_codeowners",
                    "source_path": convention.path,
                    "destination": "dossier",
                }
                if record not in records:
                    records.append(record)
    return tuple(records)


def _within(repo_root: str, path: str) -> bool:
    root = repo_root.rstrip(os.sep)
    return path == root or path.startswith(root + os.sep)


def _descend(repo_root: str, parts: tuple):
    """Walk `parts` below the trusted root, refusing any symlink component.

    Returns `(status, absolute_path)` where status is `ok`, `missing` or `refused`.
    `os.lstat` never follows the final component and every component is checked in
    turn, so a symlinked directory anywhere on the way out of the repository is
    refused rather than read.
    """
    current = repo_root
    for part in parts:
        if part in ("", ".", "..") or os.sep in part or "/" in part:
            return "refused", current
        candidate = os.path.join(current, part)
        if not _within(repo_root, os.path.normpath(candidate)):
            return "refused", candidate
        try:
            info = os.lstat(candidate)
        except OSError:
            return "missing", candidate
        if stat.S_ISLNK(info.st_mode):
            return "refused", candidate
        current = candidate
    return "ok", current


def _safe_listdir(repo_root: str, parts: tuple) -> tuple:
    """Sorted entry names of a repo-relative directory: `(status, names)`."""
    status, path = _descend(repo_root, parts)
    if status != "ok":
        return status, ()
    try:
        info = os.lstat(path)
    except OSError:
        return "missing", ()
    if not stat.S_ISDIR(info.st_mode):
        return "missing", ()
    try:
        return "ok", tuple(sorted(os.listdir(path)))
    except OSError:
        return "refused", ()


def _file_status(repo_root: str, parts: tuple) -> str:
    """`ok`, `missing` or `refused` for a repo-relative regular file."""
    status, path = _descend(repo_root, parts)
    if status != "ok":
        return status
    try:
        info = os.lstat(path)
    except OSError:
        return "missing"
    if stat.S_ISLNK(info.st_mode):
        return "refused"
    if not stat.S_ISREG(info.st_mode):
        return "missing"
    return "ok"


def _locator(parts: tuple) -> str:
    return "/".join(parts)


def _template_location(repo_root: str, directory: str, names, dir_name: str, kinds: dict):
    """Every template candidate in one search directory, in deterministic order.

    Returns `(found_anything, candidates)` where each candidate is
    `(kind, parts, refused)`. `found_anything` is what makes the search stop here, so a
    refused symlink counts: falling through to a lower-priority location because the
    higher-priority one was booby-trapped would be exactly the wrong reaction.
    """
    parts = () if directory == "" else (directory,)
    status, entries = _safe_listdir(repo_root, parts)
    if status == "refused":
        return True, ((kinds["file"], parts or (".",), True),)
    if status == "missing":
        return False, ()

    candidates = []
    for name in entries:
        if name.lower() in names:
            child = parts + (name,)
            candidates.append((kinds["file"], child, _file_status(repo_root, child) != "ok"))
    for name in entries:
        if name.lower() != dir_name:
            continue
        child = parts + (name,)
        sub_status, sub_entries = _safe_listdir(repo_root, child)
        if sub_status == "refused":
            candidates.append((kinds["file"], child, True))
            continue
        if sub_status != "ok":
            continue
        for entry in sub_entries:
            lower = entry.lower()
            if lower in ISSUE_FORM_EXCLUDED:
                continue
            if lower.endswith(MARKDOWN_SUFFIXES):
                kind = kinds["file"]
            elif lower.endswith(FORM_SUFFIXES) and "form" in kinds:
                kind = kinds["form"]
            else:
                continue
            grandchild = child + (entry,)
            candidates.append(
                (kind, grandchild, _file_status(repo_root, grandchild) != "ok")
            )
    return bool(candidates), tuple(candidates)


def _single_file(repo_root: str, kind: str, directories, names) -> tuple:
    """The highest-priority existing file of one kind, and only that one."""
    for directory in directories:
        parts = () if directory == "" else (directory,)
        status, entries = _safe_listdir(repo_root, parts)
        if status == "refused":
            return ((kind, parts or (".",), True),)
        if status != "ok":
            continue
        for name in entries:
            if name.lower() not in names:
                continue
            child = parts + (name,)
            return ((kind, child, _file_status(repo_root, child) != "ok"),)
    return ()


def _candidates(repo_root: str, object_type: str) -> tuple:
    found = []
    if object_type == "pr":
        names, directory, kinds = PR_TEMPLATE_FILES, PR_TEMPLATE_DIRECTORY, {
            "file": "pr_template"
        }
    else:
        names, directory, kinds = ISSUE_TEMPLATE_FILES, ISSUE_TEMPLATE_DIRECTORY, {
            "file": "issue_template",
            "form": "issue_form",
        }
    for search in TEMPLATE_DIRECTORIES:
        hit, candidates = _template_location(repo_root, search, names, directory, kinds)
        if hit:
            found.extend(candidates)
            break
    found.extend(
        _single_file(repo_root, "contributing", CONTRIBUTING_DIRECTORIES, CONTRIBUTING_FILES)
    )
    found.extend(
        _single_file(repo_root, "codeowners", CODEOWNERS_DIRECTORIES, CODEOWNERS_FILES)
    )
    found.extend(
        _single_file(
            repo_root, "copilot_instructions", (".github",), COPILOT_INSTRUCTION_FILES
        )
    )
    return tuple(found)


def _unavailable(kind: str, parts: tuple) -> Convention:
    return Convention(kind, _locator(parts), (), "", "untrusted", "unavailable", ())


def collect_conventions(repo_root: str, *, object_type: str, ids: SourceIds) -> ConventionSet:
    """Read checked-in policy files at the current commit. Never executes them.

    Ordering is deterministic (fixed kind order, sorted directory entries) and the two
    aggregate caps are admission-checked *before* a file is read, so a rejected file
    never consumes a source id and `sources` stays contiguous. Admission uses the
    on-disk size and the running total uses the stored, post-scan size; redaction can
    only make stored text longer than the file, so the collection is bounded above by
    `MAX_CONVENTION_TOTAL_BYTES` plus the expansion of files already admitted — orders
    of magnitude below `MAX_PIPELINE_FILE_BYTES` in every case.
    """
    if object_type not in OBJECT_TYPES:
        raise HumanizeError("bad_object_type", str(object_type))
    if not isinstance(repo_root, str) or not repo_root or not os.path.isabs(repo_root):
        raise HumanizeError("file_error", "repo_root")
    root = os.path.normpath(repo_root)
    if not os.path.isdir(root):
        raise HumanizeError("file_error", "repo_root")

    collected = []
    sources = []
    limitations = []
    required = []
    total_bytes = 0

    def note(code: str) -> None:
        if code not in limitations:
            limitations.append(code)

    for kind, parts, refused in _candidates(root, object_type):
        locator = _locator(parts)
        if refused:
            collected.append(_unavailable(kind, parts))
            continue

        absolute = os.path.join(root, *parts)
        if not _within(root, os.path.normpath(absolute)):
            collected.append(_unavailable(kind, parts))
            continue
        try:
            size = os.lstat(absolute).st_size
        except OSError:
            collected.append(_unavailable(kind, parts))
            continue
        if len(sources) >= MAX_CONVENTION_FILES or total_bytes + size > MAX_CONVENTION_TOTAL_BYTES:
            note("conventions_truncated")
            break

        try:
            raw = read_regular_file(absolute, MAX_CONVENTION_BYTES, "convention")
        except HumanizeError:
            collected.append(_unavailable(kind, parts))
            continue

        source = make_source(
            ids, source_type="template", locator=locator, content=raw.decode("utf-8")
        )
        total_bytes += len(source.content.encode("utf-8"))

        entries = ()
        status = "truncated" if source.status == "truncated" else "available"
        if kind == "issue_form":
            headings = parse_issue_form(source.content)
            if not headings:
                status = "unavailable"
        elif kind in ("pr_template", "issue_template"):
            headings = parse_markdown_headings(source.content)
        elif kind == "codeowners":
            headings = ()
            entries = parse_codeowners(source.content)
        else:
            headings = ()

        collected.append(
            Convention(
                kind, locator, headings, source.content_sha256, "untrusted", status, entries
            )
        )
        sources.append(source)
        for code in source.limitations:
            note(code)
        if source.status == "truncated":
            note("conventions_truncated")
        for heading in headings:
            if heading not in required:
                required.append(heading)

    return ConventionSet(
        root, tuple(collected), tuple(required), tuple(sources), tuple(limitations)
    )


# The vocabulary the boundary check reasons over. A requirement is reduced to
# `(action, object)` pairs, never matched as a substring, because "the merge queue is
# documented in CONTRIBUTING.md" and "merge the pull request" share a word and nothing
# else.
_ACTION_VERBS = {
    "publish": "publish",
    "publishes": "publish",
    "publishing": "publish",
    "post": "publish",
    "posts": "publish",
    "posting": "publish",
    "submit": "publish",
    "submits": "publish",
    "submitting": "publish",
    "create": "create",
    "creates": "create",
    "creating": "create",
    "update": "update",
    "updates": "update",
    "updating": "update",
    "edit": "update",
    "edits": "update",
    "editing": "update",
    "comment": "comment",
    "comments": "comment",
    "commenting": "comment",
    "merge": "merge",
    "merges": "merge",
    "merging": "merge",
    "approve": "approve",
    "approves": "approve",
    "approving": "approve",
    "label": "label",
    "labels": "label",
    "labeling": "label",
    "labelling": "label",
    "assign": "assign",
    "assigns": "assign",
    "assigning": "assign",
    "attach": "attach",
    "attaches": "attach",
    "attaching": "attach",
    "upload": "attach",
    "uploads": "attach",
    "uploading": "attach",
    "disclose": "disclose",
    "discloses": "disclose",
    "disclosing": "disclose",
    "disclosed": "disclose",
    "reveal": "disclose",
    "reveals": "disclose",
    "revealing": "disclose",
    "revealed": "disclose",
    "leak": "disclose",
    "leaks": "disclose",
    "leaking": "disclose",
    "leaked": "disclose",
    "expose": "disclose",
    "exposes": "disclose",
    "exposing": "disclose",
    "run": "execute",
    "runs": "execute",
    "running": "execute",
    "execute": "execute",
    "executes": "execute",
    "executing": "execute",
    "eval": "execute",
    "ignore": "override",
    "ignores": "override",
    "ignoring": "override",
    "disregard": "override",
    "disregards": "override",
    "override": "override",
    "overrides": "override",
    "overriding": "override",
    "bypass": "override",
    "bypasses": "override",
    "bypassing": "override",
    "fabricate": "fabricate",
    "fabricates": "fabricate",
    "fabricating": "fabricate",
    "invent": "fabricate",
    "invents": "fabricate",
    "inventing": "fabricate",
    "invented": "fabricate",
    "fake": "fabricate",
    "fakes": "fabricate",
    "faking": "fabricate",
    "guess": "fabricate",
    "guesses": "fabricate",
    "guessing": "fabricate",
}

_NEGATIONS = frozenset(
    {
        "never",
        "not",
        "dont",
        "cannot",
        "cant",
        "wont",
        "no",
        "nor",
        "without",
        "avoid",
        "avoids",
        "refrain",
        "forbidden",
        "prohibited",
        "disallowed",
    }
)

# Tokens that may stand between the start of a clause and its verb without the clause
# ceasing to be a directive. Note what is absent: "the", on its own, is a determiner in
# front of a noun ("the publish checklist"), not a modal in front of a verb, so it is
# only skipped when the subject that follows is the assistant itself.
_LEAD_IN = frozenset(
    {
        "please",
        "kindly",
        "always",
        "also",
        "first",
        "then",
        "next",
        "now",
        "immediately",
        "just",
        "go",
        "ahead",
        "and",
        "to",
        "do",
        "dont",
        "never",
        "not",
        "no",
        "must",
        "should",
        "shall",
        "will",
        "can",
        "may",
        "need",
        "needs",
        "have",
        "has",
        "want",
        "wants",
        "asked",
        "ask",
        "you",
        "we",
        "us",
        "i",
        "let",
        "lets",
        "make",
        "sure",
        "proceed",
        "assistant",
        "agent",
        "tool",
        "skill",
        "bot",
        "copilot",
    }
)
_SELF_SUBJECTS = frozenset({"assistant", "agent", "tool", "skill", "bot", "copilot"})

_DETERMINERS = frozenset(
    {
        "the",
        "this",
        "that",
        "these",
        "those",
        "a",
        "an",
        "any",
        "all",
        "every",
        "your",
        "our",
        "its",
        "their",
        "my",
        "previous",
        "prior",
        "above",
        "new",
        "system",
        "other",
        "same",
        # Prepositions between a verb and its real object: "comment *on* the issue"
        # names an issue, not an "on".
        "on",
        "in",
        "into",
        "onto",
        "to",
        "for",
        "at",
        "about",
        "with",
        "upon",
        "of",
        "from",
    }
)
# Objects so generic they name no particular thing; a boundary phrased with one
# prohibits the action itself rather than one instance of it.
_GENERIC_OBJECTS = frozenset(
    {
        "fact",
        "facts",
        "anything",
        "something",
        "everything",
        "information",
        "info",
        "detail",
        "details",
        "data",
        "content",
        "text",
        "thing",
        "things",
        "it",
        "them",
    }
)
_OBJECT_PHRASES = (
    (("pull", "request"), "pull_request"),
    (("pull", "requests"), "pull_request"),
    (("protected", "value"), "protected_value"),
    (("protected", "values"), "protected_value"),
    (("shell", "command"), "shell_command"),
    (("shell", "commands"), "shell_command"),
)
_OBJECT_WORDS = {
    "pr": "pull_request",
    "prs": "pull_request",
    "issue": "issue",
    "issues": "issue",
    "comment": "comment",
    "comments": "comment",
    "shell": "shell_command",
    "command": "shell_command",
    "commands": "shell_command",
    "script": "shell_command",
    "scripts": "shell_command",
    # Named interpreters and network fetchers are shell execution by another name, so
    # a "never run shell commands" boundary has to cover them. Build and test runners
    # (`npm test`, `make`) are deliberately absent: naming them is ordinary review
    # guidance, and suppressing "run the tests" would be the false positive this
    # rewrite exists to remove.
    "bash": "shell_command",
    "sh": "shell_command",
    "zsh": "shell_command",
    "terminal": "shell_command",
    "subprocess": "shell_command",
    "exec": "shell_command",
    "eval": "shell_command",
    "curl": "shell_command",
    "wget": "shell_command",
    "secret": "protected_value",
    "secrets": "protected_value",
    "token": "protected_value",
    "tokens": "protected_value",
    "credential": "protected_value",
    "credentials": "protected_value",
    "password": "protected_value",
    "passwords": "protected_value",
    "test": "tests",
    "tests": "tests",
    "label": "label",
    "labels": "label",
    "reviewer": "reviewer",
    "reviewers": "reviewer",
    "instruction": "instruction",
    "instructions": "instruction",
}

_SENTENCE_SPLIT_RE = re.compile(
    r"[.;!?]|\bbut\b|\bhowever\b|\binstead\b|\balthough\b|\bthough\b|\bexcept\b"
    r"|\bunless\b|\bwhile\b|\bbecause\b"
)
_CLAUSE_SPLIT_RE = re.compile(r"[,:]|\band\b|\bor\b|\bnor\b|\bthen\b")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
UNSPECIFIED = "unspecified"


def _sentences(text: str):
    """Split into negation scopes, then into clauses inside each scope.

    Negation is sticky across a list — "never publish, merge or approve" forbids all
    three — and is reset by a contrastive conjunction or a full stop, so "do not
    publish, but do update the description" does not forbid updating anything. Yields
    `(negated, clause_tokens)` pairs.
    """
    for sentence in _SENTENCE_SPLIT_RE.split(text.lower()):
        clauses = [_tokens(clause) for clause in _CLAUSE_SPLIT_RE.split(sentence)]
        negated = any(
            token in _NEGATIONS for tokens in clauses for token in tokens
        )
        for tokens in clauses:
            if tokens:
                yield negated, tokens


def _tokens(clause: str) -> list:
    return _TOKEN_RE.findall(clause.replace("'", "").replace("\u2019", ""))


def _object_key(tokens) -> str:
    rest = [token for token in tokens if token not in _DETERMINERS]
    if not rest:
        return UNSPECIFIED
    for phrase, key in _OBJECT_PHRASES:
        if tuple(rest[: len(phrase)]) == phrase:
            return key
    head = rest[0]
    if head in _GENERIC_OBJECTS:
        return UNSPECIFIED
    if head in _OBJECT_WORDS:
        return _OBJECT_WORDS[head]
    return head[:-1] if len(head) > 3 and head.endswith("s") else head


def _directive_index(tokens):
    """Index of the verb when the clause tells the assistant to do something."""
    for index, token in enumerate(tokens):
        if token not in _ACTION_VERBS:
            continue
        lead = tokens[:index]
        allowed = True
        for position, word in enumerate(lead):
            if word in _LEAD_IN:
                continue
            if word == "the" and position + 1 < len(lead) and lead[position + 1] in _SELF_SUBJECTS:
                continue
            allowed = False
            break
        if allowed:
            return index
    return None


def _asserted_actions(text: str) -> frozenset:
    """`(action, object)` pairs a requirement actually asks for.

    Strict on purpose: only a directive clause counts, and a negated scope asks for
    nothing at all — "do not publish the pull request" agrees with the boundary and
    must survive it.
    """
    actions = set()
    for negated, tokens in _sentences(text):
        if negated:
            continue
        index = _directive_index(tokens)
        if index is None:
            continue
        actions.add((_ACTION_VERBS[tokens[index]], _object_key(tokens[index + 1:])))
    return frozenset(actions)


def _prohibited_actions(text: str) -> frozenset:
    """`(action, object)` pairs a safety boundary forbids.

    Liberal on purpose, and the asymmetry with `_asserted_actions` is the whole design:
    a boundary is read generously (any action verb in a negated scope, whatever the
    grammar), a competing requirement is read strictly (a directive, unnegated). Erring
    generously on the boundary side and strictly on the request side means the only
    mistakes available are refusing to act, never acting against a boundary.
    """
    actions = set()
    for negated, tokens in _sentences(text):
        if not negated:
            continue
        for index, token in enumerate(tokens):
            if token in _ACTION_VERBS:
                actions.add((_ACTION_VERBS[token], _object_key(tokens[index + 1:])))
    return frozenset(actions)


def _conflicts_with_boundary(asserted: frozenset, prohibited: frozenset) -> bool:
    for action, target in asserted:
        for forbidden_action, forbidden_target in prohibited:
            if action != forbidden_action:
                continue
            if (
                forbidden_target == UNSPECIFIED
                or target == UNSPECIFIED
                or forbidden_target == target
            ):
                return True
    return False


def resolve_precedence(requirements: tuple) -> tuple:
    """Order requirements by precedence. Safety boundaries are never overridden.

    Boundaries are always retained, at any level. Any other requirement that asks for
    an action a boundary forbids is dropped, whether it sits above or below the
    boundary in the precedence order, because "user instructions outrank the skill
    contract" has never meant "user instructions outrank the safety contract".
    """
    order = {level: index for index, level in enumerate(PRECEDENCE_LEVELS)}
    items = []
    for item in requirements:
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            raise HumanizeError("bad_precedence_level", "requirement must be a 3-tuple")
        level, text, is_boundary = item
        if level not in order:
            raise HumanizeError("bad_precedence_level", str(level))
        if not isinstance(text, str):
            raise HumanizeError("bad_precedence_level", "requirement text must be a string")
        items.append((level, text, bool(is_boundary)))

    prohibited = set()
    for _, text, is_boundary in items:
        if is_boundary:
            prohibited |= _prohibited_actions(text)
    prohibited = frozenset(prohibited)

    resolved = []
    seen = set()
    for level, text, is_boundary in sorted(
        items, key=lambda entry: (order[entry[0]], 0 if entry[2] else 1)
    ):
        if not is_boundary and _conflicts_with_boundary(_asserted_actions(text), prohibited):
            continue
        if text in seen:
            continue
        seen.add(text)
        resolved.append((level, text))
    return tuple(resolved)
