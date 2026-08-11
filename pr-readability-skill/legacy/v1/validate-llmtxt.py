#!/usr/bin/env python3
"""Validate a human-readable-issue `llm.txt` sidecar against the house schema.

Mechanical guardrails only. Judgment (is the prose actually clear, is the claim
actually proven) stays with the reviewer and the skill. This script enforces the
things a prompt cannot guarantee: required keys, legal enums, every claim carries
a source + metric, and NO customer/tenant names or bare tenant ids leak in.

Usage:
    validate-llmtxt.py FILE.llm.txt [FILE2.llm.txt ...]
    validate-llmtxt.py --scan FILE            # leak-scan any file (e.g. an issue body)
    validate-llmtxt.py --self-test            # validate the shipped fixtures

Exit codes: 0 = all clean (warnings allowed), 1 = validation error, 2 = usage error.
"""
from __future__ import annotations

import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is expected but not stdlib
    yaml = None

HERE = os.path.dirname(os.path.abspath(__file__))

REQUIRED_KEYS = [
    "issue_kind", "title", "one_line", "status", "severity", "owning_area",
    "proven", "not_claimed", "mechanism", "related_issues", "incident_ref",
    "credible_record", "data_handling",
]
OPTIONAL_KEYS = {"asks", "first_action", "read_token"}

ISSUE_KIND = {"correctness-bug", "capacity-risk", "observability-gap", "process-tooling", "epic"}
STATUS = {"proven", "incident-backed", "indicated", "refuted"}
SEVERITY = {"high", "medium", "low"}

MECH_FIELDS = ["id", "claim", "source", "metric", "evidence_file"]
LIST_KEYS = ["proven", "not_claimed", "related_issues"]

# High-precision leak patterns. A tenant/business/account id with a numeric
# value is always a leak (the word alone, e.g. "business_id is not tagged", is
# fine and appears in real fixtures — the NUMBER is what we forbid). The
# character class after the keyword absorbs markdown/quoting junk (backticks,
# colons, quotes) so `business_id`: `4471002` is caught too, but stops at any
# letter so "business_id is not tagged" stays clean.
ID_LEAK = re.compile(
    r"\b(business|tenant|account|org|organization|customer|enterprise|user)_?id\b[\s:=#`'\"*]*\d{3,}",
    re.IGNORECASE,
)


def load_denylist() -> list[str]:
    path = os.path.join(HERE, "tenant-denylist.txt")
    names = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                names.append(line)
    return names


def scan_leaks(text: str, denylist: list[str]) -> list[str]:
    errors = []
    for m in ID_LEAK.finditer(text):
        errors.append(f"tenant/account id leak: {m.group(0).strip()!r} (named data belongs in the xlsx, not the issue)")
    for name in denylist:
        if re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE):
            errors.append(f"denylisted name leak: {name!r} (named data belongs in the xlsx, not the issue)")
    return errors


def parse(path: str) -> tuple[dict | None, str, list[str]]:
    raw = open(path, encoding="utf-8").read()
    if yaml is None:
        return None, raw, ["PyYAML not installed: cannot parse sidecar (pip install pyyaml)"]
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        return None, raw, [f"not valid YAML: {e}"]
    if not isinstance(data, dict):
        return None, raw, ["sidecar is not a mapping of keys"]
    return data, raw, []


def validate_schema(data: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    for key in REQUIRED_KEYS:
        if key not in data or data[key] in (None, "", [], {}):
            errors.append(f"missing/empty required key: {key}")

    unknown = set(data) - set(REQUIRED_KEYS) - OPTIONAL_KEYS
    for key in sorted(unknown):
        warnings.append(f"unknown key (typo? or extend the schema): {key}")

    if data.get("issue_kind") not in ISSUE_KIND:
        errors.append(f"issue_kind not in {sorted(ISSUE_KIND)}: {data.get('issue_kind')!r}")
    if data.get("status") not in STATUS:
        errors.append(f"status not in {sorted(STATUS)}: {data.get('status')!r}")
    if data.get("severity") not in SEVERITY:
        errors.append(f"severity not in {sorted(SEVERITY)}: {data.get('severity')!r}")

    for key in LIST_KEYS:
        if key in data and not isinstance(data[key], list):
            errors.append(f"{key} must be a list")

    one_line = data.get("one_line")
    if isinstance(one_line, str) and len(one_line) > 200:
        warnings.append(f"one_line is {len(one_line)} chars; aim for < ~140 (it is the skim line)")

    mech = data.get("mechanism")
    if isinstance(mech, list):
        for i, item in enumerate(mech):
            if not isinstance(item, dict):
                errors.append(f"mechanism[{i}] is not a mapping")
                continue
            for field in MECH_FIELDS:
                if not item.get(field):
                    errors.append(f"mechanism[{i}] ({item.get('id', '?')}) missing {field}")
    elif "mechanism" in data:
        errors.append("mechanism must be a list of {id, claim, source, metric, evidence_file}")

    # Cross-field: an incident-backed claim must name its incident.
    if data.get("status") == "incident-backed":
        ref = str(data.get("incident_ref", "")).strip().lower()
        if ref in ("", "none", "none.", "n/a"):
            errors.append("status is incident-backed but incident_ref is empty/none")

    # The data-handling guardrail line must actually assert no names.
    dh = str(data.get("data_handling", "")).lower()
    if dh and not ("no customer" in dh or "no tenant" in dh):
        warnings.append("data_handling should state 'no customer/tenant names …' explicitly")

    return errors, warnings


def extract_embedded(md_path: str) -> str | None:
    """Pull the fenced block inside the <details> llm.txt block of an issue body."""
    body = open(md_path, encoding="utf-8").read()
    m = re.search(r"<details>.*?```(?:\w+)?\n(.*?)```.*?</details>", body, re.DOTALL)
    return m.group(1) if m else None


def _parse_yaml_map(text: str) -> dict | None:
    if yaml is None:
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def check_dualship(sidecar_path: str) -> list[str]:
    """WARN only on *semantic* drift between the standalone sidecar and the
    body-embedded copy. Cosmetic YAML differences (quoting, whitespace) are
    ignored; a changed value (e.g. a conflicting credible_record) is flagged
    with the exact keys that differ."""
    md_path = sidecar_path[: -len(".llm.txt")] + ".md"
    if not os.path.exists(md_path):
        return []
    embedded = extract_embedded(md_path)
    if embedded is None:
        return [f"dual-ship: {os.path.basename(md_path)} has no <details> llm.txt block"]
    ed = _parse_yaml_map(embedded)
    sd = _parse_yaml_map(open(sidecar_path, encoding="utf-8").read())
    if ed is None or sd is None or ed == sd:
        return []
    diff = sorted(k for k in set(ed) | set(sd) if ed.get(k) != sd.get(k))
    return [f"dual-ship: embedded copy in {os.path.basename(md_path)} differs on: {', '.join(diff)}"]


def validate_file(path: str, denylist: list[str]) -> tuple[list[str], list[str]]:
    data, raw, load_errs = parse(path)
    if load_errs:
        return load_errs, []
    errors, warnings = validate_schema(data)
    errors += scan_leaks(raw, denylist)
    warnings += check_dualship(path)
    return errors, warnings


def report(path: str, errors: list[str], warnings: list[str]) -> None:
    label = os.path.basename(path)
    if errors:
        print(f"FAIL  {label}")
    elif warnings:
        print(f"WARN  {label}")
    else:
        print(f"OK    {label}")
    for w in warnings:
        print(f"        warn: {w}")
    for e in errors:
        print(f"        error: {e}")


def run(paths: list[str]) -> int:
    denylist = load_denylist()
    failed = False
    for path in paths:
        if not os.path.exists(path):
            print(f"FAIL  {path}\n        error: file not found")
            failed = True
            continue
        errors, warnings = validate_file(path, denylist)
        report(path, errors, warnings)
        failed = failed or bool(errors)
    return 1 if failed else 0


def self_test() -> int:
    fixtures = os.path.normpath(os.path.join(HERE, "..", "github-drafts", "2026-08-10-refile", "issues"))
    good = [
        os.path.join(fixtures, n) for n in (
            "5933-lease-outlive.llm.txt", "5935-observability.llm.txt", "deprovision-capacity.llm.txt",
        )
    ] + [os.path.join(HERE, "epic-draft.llm.txt")]
    denylist = load_denylist()
    ok = True
    print("== self-test: real sidecars must have zero errors ==")
    for path in good:
        errors, warnings = validate_file(path, denylist)
        report(path, errors, warnings)
        ok = ok and not errors
    print("\n== self-test: a crafted bad sidecar must fail ==")
    bad = """issue_kind: made-up-kind
title: broken example
one_line: missing owning_area and leaks a tenant
status: definitely
severity: critical
proven:
  - business_id: 4471002 ran 1682s for Northwind Traders
not_claimed:
  - nothing
mechanism:
  - id: X1
    claim: a claim with no source or metric
related_issues: [enterprise-primitives#1]
incident_ref: none
credible_record: "test"
data_handling: "unspecified"
"""
    tmp = os.path.join(HERE, ".self-test-bad.llm.txt")
    open(tmp, "w", encoding="utf-8").write(bad)
    try:
        errors, warnings = validate_file(tmp, denylist)
        report(tmp, errors, warnings)
        caught = {
            "bad issue_kind": any("issue_kind" in e for e in errors),
            "bad status": any("status not in" in e for e in errors),
            "bad severity": any("severity" in e for e in errors),
            "name leak": any("Northwind" in e for e in errors),
            "id leak": any("id leak" in e for e in errors),
            "mechanism missing fields": any("missing metric" in e or "missing source" in e for e in errors),
            "missing keys": any("missing/empty required key" in e for e in errors),
        }
        print("\n  crafted-failure checks:")
        for name, hit in caught.items():
            print(f"    {'✓' if hit else '✗ MISSED'}  {name}")
        ok = ok and all(caught.values())
    finally:
        os.remove(tmp)
    print("\nSELF-TEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    args = argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--self-test":
        return self_test()
    if args[0] == "--scan":
        if len(args) < 2:
            print("usage: --scan FILE")
            return 2
        denylist = load_denylist()
        failed = False
        for path in args[1:]:
            errs = scan_leaks(open(path, encoding="utf-8").read(), denylist)
            report(path, errs, [])
            failed = failed or bool(errs)
        return 1 if failed else 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
