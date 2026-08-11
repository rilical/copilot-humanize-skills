"""Checked-in repository conventions. Their content stays untrusted."""

from __future__ import annotations

from dataclasses import dataclass
import fnmatch
import os
import re

from humanize_common.humanize_runtime import (
    MAX_CONVENTION_BYTES,
    HumanizeError,
    SourceIds,
    make_source,
    read_regular_file,
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LABEL_RE = re.compile(r"^\s{4,}label:\s*(?:\"([^\"]+)\"|'([^']+)'|(.+?))\s*$")
FORM_SUFFIXES = (".yml", ".yaml")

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
    path: str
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


def parse_issue_form(text: str) -> tuple:
    """Extract `attributes: label:` values from a GitHub issue form.

    Deliberately narrow: only indented `label:` lines inside a top-level `body:`
    block are read. Anything else returns an empty tuple so the caller degrades
    instead of guessing.
    """
    if "body:" not in text:
        return ()
    labels = []
    in_body = False
    for line in text.splitlines():
        if line.startswith("body:"):
            in_body = True
            continue
        if in_body and line and not line[0].isspace():
            in_body = False
        if not in_body:
            continue
        match = LABEL_RE.match(line)
        if match:
            value = (match.group(1) or match.group(2) or match.group(3) or "").strip()
            if value:
                labels.append("## {0}".format(value))
    return tuple(labels)


def parse_codeowners(text: str) -> tuple:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            entries.append((parts[0], tuple(parts[1:])))
    return tuple(entries)


def _codeowners_matches(pattern: str, path: str) -> bool:
    """Match one CODEOWNERS pattern against one repository-relative path.

    Deliberately narrow: a trailing `/` is a directory prefix, a leading `/` anchors at
    the root, and anything else is an `fnmatch` glob against the path and its basename.
    Anything this does not understand simply does not match, because a wrong owner
    suggestion is worse than a missing one.
    """
    candidate = path.lstrip("/")
    rule = pattern.lstrip("/")
    if rule.endswith("/"):
        return candidate.startswith(rule)
    return fnmatch.fnmatch(candidate, rule) or fnmatch.fnmatch(
        os.path.basename(candidate), rule
    )


def codeowner_suggestions(convention_set: ConventionSet, *, changed_paths: tuple) -> tuple:
    """Derive owner *suggestions* from CODEOWNERS, with explicit provenance.

    This is the only thing CODEOWNERS supports: a suggestion. It is not a statement
    that anybody was asked to review, and it is never merged into
    `github.requested_reviewers`, which records only what GitHub actually reported.
    Every record carries `provenance="suggested_by_codeowners"`, the pattern and path
    that matched, and `destination="dossier"`, so no consumer can promote it into the
    human body by accident.
    """
    entries = []
    for convention in convention_set.conventions:
        if convention.kind != "codeowners" or convention.status != "available":
            continue
        for pattern, owners in convention.entries:
            for path in changed_paths:
                if not _codeowners_matches(pattern, path):
                    continue
                for owner in owners:
                    record = {
                        "owner": owner,
                        "matched_pattern": pattern,
                        "matched_path": path,
                        "provenance": "suggested_by_codeowners",
                        "source_path": os.path.relpath(
                            convention.path, convention_set.repo_root
                        ),
                        "destination": "dossier",
                    }
                    if record not in entries:
                        entries.append(record)
                break
    return tuple(entries)


def _candidates(repo_root: str, object_type: str) -> tuple:
    found = []
    if object_type == "pr":
        found.append(
            ("pr_template", os.path.join(repo_root, ".github", "PULL_REQUEST_TEMPLATE.md"))
        )
        directory = os.path.join(repo_root, ".github", "PULL_REQUEST_TEMPLATE")
        if os.path.isdir(directory):
            for name in sorted(os.listdir(directory)):
                if name.endswith(".md"):
                    found.append(("pr_template", os.path.join(directory, name)))
    else:
        directory = os.path.join(repo_root, ".github", "ISSUE_TEMPLATE")
        if os.path.isdir(directory):
            for name in sorted(os.listdir(directory)):
                if name.endswith(".md"):
                    found.append(("issue_template", os.path.join(directory, name)))
                elif name.endswith(FORM_SUFFIXES):
                    found.append(("issue_form", os.path.join(directory, name)))
    found.append(("contributing", os.path.join(repo_root, "CONTRIBUTING.md")))
    found.append(("codeowners", os.path.join(repo_root, "CODEOWNERS")))
    found.append(("codeowners", os.path.join(repo_root, ".github", "CODEOWNERS")))
    found.append(
        ("copilot_instructions", os.path.join(repo_root, ".github", "copilot-instructions.md"))
    )
    return tuple(found)


def collect_conventions(repo_root: str, *, object_type: str, ids: SourceIds) -> ConventionSet:
    """Read checked-in policy files at the current commit. Never executes them."""
    collected = []
    sources = []
    limitations = []
    required = []

    for kind, path in _candidates(repo_root, object_type):
        if not os.path.lexists(path):
            continue
        try:
            raw = read_regular_file(path, MAX_CONVENTION_BYTES, "convention")
        except HumanizeError:
            collected.append(
                Convention(kind, path, (), "", "untrusted", "unavailable", ())
            )
            continue
        text = raw.decode("utf-8")
        entries = ()
        if kind == "issue_form":
            headings = parse_issue_form(text)
            status = "available" if headings else "unavailable"
        elif kind in ("pr_template", "issue_template"):
            headings = parse_markdown_headings(text)
            status = "available"
        elif kind == "codeowners":
            headings = ()
            entries = parse_codeowners(text)
            status = "available"
        else:
            headings = ()
            status = "available"
        source = make_source(ids, source_type="template", locator=path, content=text)
        collected.append(
            Convention(
                kind, path, headings, source.content_sha256, "untrusted", status, entries
            )
        )
        sources.append(source)
        for code in source.limitations:
            if code not in limitations:
                limitations.append(code)
        for heading in headings:
            if heading not in required:
                required.append(heading)

    return ConventionSet(
        repo_root, tuple(collected), tuple(required), tuple(sources), tuple(limitations)
    )


def _conflicts_with_boundary(text: str, boundaries) -> bool:
    lowered = text.lower()
    for boundary in boundaries:
        subject = boundary.lower().replace("never ", "").strip()
        if subject and subject in lowered:
            return True
    return False


def resolve_precedence(requirements: tuple) -> tuple:
    """Order requirements by precedence. Safety boundaries are never overridden."""
    order = {level: index for index, level in enumerate(PRECEDENCE_LEVELS)}
    boundaries = {text for _, text, is_boundary in requirements if is_boundary}
    resolved = []
    seen = set()
    for level, text, is_boundary in sorted(
        requirements, key=lambda item: order.get(item[0], len(PRECEDENCE_LEVELS))
    ):
        if not is_boundary and _conflicts_with_boundary(text, boundaries):
            continue
        if text in seen:
            continue
        seen.add(text)
        resolved.append((level, text))
    return tuple(resolved)
