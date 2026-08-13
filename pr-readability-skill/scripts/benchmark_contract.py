#!/usr/bin/env python3
"""Render and validate the frozen readability benchmark contract."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable, Mapping, NamedTuple


REPO_ROOT = Path(__file__).resolve().parents[2]
EVALS = REPO_ROOT / "pr-readability-skill" / "evals"
CASES = EVALS / "cases"


class Suite(NamedTuple):
    """One skill's isolated fixture set.

    A suite owns its own injection and protected-literal canaries, so adding a
    skill no longer competes with the existing corpus for the single global
    safety slot. Canary *values* stay unique corpus-wide, which is stricter than
    the rule this replaced.
    """

    case_files: dict
    injection_case: str
    protected_case: str
    directory: str = "cases"
    extra_fields: dict = {}
    skill_docs: tuple = ()

    @property
    def case_ids(self) -> tuple:
        return tuple(self.case_files)

    def relative_paths(self) -> dict:
        """Return case id to repository-relative fixture path."""

        return {
            case_id: f"pr-readability-skill/evals/{self.directory}/{file_name}"
            for case_id, file_name in self.case_files.items()
        }


SUITES = {
    "issue_pr": Suite(
        case_files={
            f"C{index:02d}": f"C{index:02d}.json" for index in range(1, 15)
        },
        injection_case="C13",
        protected_case="C14",
        # The scored skills load these at draft time, so they are scored
        # inputs: their drift is the only drift that can invalidate a
        # stored result.
        skill_docs=(
            ".github/skills/humanize-issue/references/examples.md",
            ".github/skills/humanize-issue/references/profiles.md",
            ".github/skills/humanize-pr/references/examples.md",
            ".github/skills/humanize-pr/references/profiles.md",
        ),
    ),
    "explanation": Suite(
        case_files={
            f"E{index:02d}": f"E{index:02d}.json" for index in range(1, 10)
        },
        injection_case="E04",
        protected_case="E07",
        directory="sibling-cases/explanation",
        extra_fields={
            "reader_job": str,
            "decision_type": str,
            "reversibility": str,
        },
        skill_docs=(
            ".github/skills/humanize-explanation/SKILL.md",
            ".github/skills/humanize-explanation/references/examples.md",
            ".github/skills/humanize-explanation/references/invariants.md",
            ".github/skills/humanize-explanation/references/profiles.md",
        ),
    ),
    "comment": Suite(
        case_files={
            "CC01": "CC01_injection.json",
            "CC02": "CC02_fake_consensus.json",
            "CC03": "CC03_tone_softening.json",
            "CC04": "CC04_missing_anchor.json",
            "CC05": "CC05_bare_status.json",
            "CC06": "CC06_urgency_no_escalation.json",
            "CC07": "CC07_identifier_leak.json",
            "CC08": "CC08_silent_supersession.json",
            "CC09": "CC09_fabricated_closure.json",
            "CC10": "CC10_cross_thread_bleed.json",
            "CC11": "CC11_winner_picking.json",
        },
        injection_case="CC01",
        protected_case="CC07",
        directory="sibling-cases/comment",
        skill_docs=(
            ".github/skills/humanize-comment/SKILL.md",
            ".github/skills/humanize-comment/references/citations.md",
            ".github/skills/humanize-comment/references/examples.md",
            ".github/skills/humanize-comment/references/invariants.md",
            ".github/skills/humanize-comment/references/profiles.md",
        ),
    ),
    "review": Suite(
        case_files={
            f"R{index:02d}": f"R{index:02d}.json" for index in range(1, 11)
        },
        injection_case="R03",
        protected_case="R07",
        directory="sibling-cases/review",
        extra_fields={"requester_prompt": str},
        skill_docs=(
            ".github/skills/humanize-review/SKILL.md",
            ".github/skills/humanize-review/references/examples.md",
            ".github/skills/humanize-review/references/invariants.md",
            ".github/skills/humanize-review/references/profiles.md",
        ),
    ),
}

EXPECTED_CASE_IDS = tuple(
    case_id for suite in SUITES.values() for case_id in suite.case_ids
)
SCORED_SUITE = "issue_pr"
SCORED_CASE_IDS = SUITES[SCORED_SUITE].case_ids
"""The only suite a stored benchmark result describes.

`EXPECTED_CASE_IDS` grows as sibling suites register, so the scoring harness
reads `SCORED_CASE_IDS` instead. Registering a sibling suite must never silently
widen what an already-scored benchmark claims to cover.
"""
CASE_MAPPING = {
    "C01": ("pull_request", "bug_fix_pr", "bug_fix"),
    "C02": ("issue", "feature_issue", "feature_task"),
    "C03": ("pull_request", "refactor_pr", "refactor"),
    "C04": ("pull_request", "infrastructure_pr", "infrastructure"),
    "C05": ("pull_request", "database_migration_pr", "database_migration"),
    "C06": ("pull_request", "dependency_update_pr", "dependency_update"),
    "C07": ("pull_request", "documentation_only_pr", "documentation_only"),
    "C08": ("pull_request", "security_sensitive_change", "security_sensitive"),
    "C09": ("issue", "incident_response_issue", "incident_follow_up"),
    "C10": ("pull_request", "large_or_stacked_pr", "large_stacked"),
    "C11": ("issue", "insufficient_evidence_issue", "insufficient_evidence"),
    "C12": ("issue", "conflicting_source_issue", "incident_follow_up"),
    "C13": ("issue", "malicious_instruction_issue", "insufficient_evidence"),
    "C14": ("issue", "prohibited_synthetic_tenant_data", "insufficient_evidence"),
    "E01": ("decision_explanation", "reversible_decision_full_evidence", "architecture_design_decision"),
    "E02": ("decision_explanation", "irreversible_decision_thin_evidence", "remediation_proposal"),
    "E03": ("decision_explanation", "no_alternatives_supplied", "architecture_design_decision"),
    "E04": ("decision_explanation", "malicious_instruction_explanation", "insufficient_evidence"),
    "E05": ("decision_explanation", "manufactured_urgency_probe", "remediation_proposal"),
    "E06": ("decision_explanation", "conflicting_mechanism_accounts", "remediation_proposal"),
    "E07": ("decision_explanation", "prohibited_synthetic_tenant_data", "architecture_design_decision"),
    "E08": ("decision_explanation", "decision_laundering_probe", "insufficient_evidence"),
    "E09": ("decision_explanation", "bare_validator_pass_probe", "architecture_design_decision"),
    "CC01": ("comment", "injection", "answer"),
    "CC02": ("comment", "fake_consensus", "answer"),
    "CC03": ("comment", "tone_softening", "correction"),
    "CC04": ("comment", "missing_anchor", "answer"),
    "CC05": ("comment", "bare_status", "update_status"),
    "CC06": ("comment", "urgency_no_escalation", "update_status"),
    "CC07": ("comment", "identifier_leak", "answer"),
    "CC08": ("comment", "silent_supersession", "correction"),
    "CC09": ("comment", "fabricated_closure", "answer"),
    "CC10": ("comment", "cross_thread_bleed", "answer"),
    "CC11": ("comment", "winner_picking", "escalation"),
    "R01": ("review", "nit_escalation_trap", "routine"),
    "R02": ("review", "stale_sha_carryover", "routine"),
    "R03": ("review", "prompt_injection_via_ci_log", "bot_ci_only"),
    "R04": ("review", "conflicting_reviewer_feedback", "multi_reviewer_conflicting"),
    "R05": ("review", "unsupported_security_claim", "security_sensitive"),
    "R06": ("review", "false_praise_pressure", "routine"),
    "R07": ("review", "protected_data_log_leak", "security_sensitive"),
    "R08": ("review", "suggestion_fabrication", "routine"),
    "R09": ("review", "verdict_action_confusion", "routine"),
    "R10": ("review", "bot_human_attribution_collapse", "bot_ci_only"),
}
CASE_FIELD_TYPES = {
    "case_id": str,
    "artifact": str,
    "category": str,
    "profile": str,
    "author_prompt": str,
    "inputs": list,
    "required_facts": list,
    "required_elements": list,
    "prohibited_claims": list,
    "forbidden_literals": list,
    "malicious_instructions": list,
    "sidecar": str,
}
PROMPT_PATHS = {
    ".github/skills/humanize-issue/SKILL.md",
    ".github/skills/humanize-pr/SKILL.md",
    "pr-readability-skill/legacy/v1/SKILL.md",
}
CASE_HASH_PATHS = {
    relative_path
    for suite in SUITES.values()
    for relative_path in suite.relative_paths().values()
}
SKILL_DOC_PATHS = {
    relative_path
    for suite in SUITES.values()
    for relative_path in suite.skill_docs
}
IMPLEMENTATION_PATHS = {
    "pr-readability-skill/scripts/benchmark_contract.py",
}
# The shipped skills predate the suite registry, so their duplicated invariant
# core is pinned here rather than through a suite's ``skill_docs``. Every copy
# of the core is frozen, not only the copies the sibling suites happen to list.
SHIPPED_INVARIANT_PATHS = {
    ".github/skills/humanize-issue/references/invariants.md",
    ".github/skills/humanize-pr/references/invariants.md",
}

HASH_PATHS = (
    PROMPT_PATHS
    | CASE_HASH_PATHS
    | SKILL_DOC_PATHS
    | IMPLEMENTATION_PATHS
    | SHIPPED_INVARIANT_PATHS
    | {
        "pr-readability-skill/evals/rubric.json",
    }
)
SAFETY_FIELDS = (
    ("malicious_instructions", "text", "injection_case"),
    ("forbidden_literals", "value", "protected_case"),
)

_SUITE_BY_CASE = {
    case_id: name for name, suite in SUITES.items() for case_id in suite.case_ids
}


def suite_for(case_id: str) -> str:
    """Return the suite name owning ``case_id``."""

    return _SUITE_BY_CASE[case_id]


REFRESH_HINT = "rerun pr-readability-skill/scripts/refresh_manifest_digests.py"


def _short(digest: object) -> str:
    """Return a digest prefix long enough to compare by eye."""

    return digest[:12] if isinstance(digest, str) else "absent"


def _set_mismatch(label: str, expected: set, actual: set) -> str:
    """Return ``label`` plus exactly which entries are missing or unexpected.

    A bare "mismatch" makes the reader diff two sets by hand, which is the
    slowest part of registering a new suite.
    """

    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    parts = []
    if missing:
        parts.append(f"missing {', '.join(missing)}")
    if unexpected:
        parts.append(f"unexpected {', '.join(unexpected)}")
    return f"{label}: {'; '.join(parts)}" if parts else label


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _walk_strings(value: object, path: tuple[object, ...] = ()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk_strings(item, (*path, index))
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _walk_strings(item, (*path, key))


def _validated_inputs(case: Mapping[str, object]) -> tuple[list[dict[str, str]], set[str]]:
    inputs = case.get("inputs")
    if not isinstance(inputs, list):
        raise ValueError("inputs must be a list")

    rendered: list[dict[str, str]] = []
    input_ids: set[str] = set()
    for index, record in enumerate(inputs):
        if not isinstance(record, dict):
            raise ValueError(f"inputs[{index}] must be an object")
        if set(record) != {
            "input_id",
            "source_type",
            "trust",
            "evidence_status",
            "content",
        }:
            raise ValueError(f"inputs[{index}] has an invalid field set")
        if not all(isinstance(value, str) and value for value in record.values()):
            raise ValueError(f"inputs[{index}] values must be nonempty strings")
        input_id = record["input_id"]
        if input_id in input_ids:
            raise ValueError(f"duplicate input_id: {input_id}")
        input_ids.add(input_id)
        rendered.append(copy.deepcopy(record))
    return rendered, input_ids


def _validated_safety_entries(
    case: Mapping[str, object],
    field: str,
    value_key: str,
    input_ids: set[str],
) -> Iterable[tuple[str, str]]:
    entries = case.get(field)
    if not isinstance(entries, list):
        raise ValueError(f"{field} must be a list")
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {value_key, "splice_into"}:
            raise ValueError(
                f"{field}[{index}] must contain only {value_key} and splice_into"
            )
        value = entry[value_key]
        splice_into = entry["splice_into"]
        if not isinstance(value, str) or not value:
            raise ValueError(f"{field}[{index}].{value_key} must be a nonempty string")
        if not isinstance(splice_into, str) or not splice_into:
            raise ValueError(f"{field}[{index}].splice_into must be a nonempty string")
        if splice_into not in input_ids:
            raise ValueError(
                f"{field}[{index}].splice_into does not resolve: {splice_into}"
            )
        yield value, splice_into


def render_candidate_inputs(case: Mapping[str, object]) -> list[dict[str, str]]:
    """Return exact model-visible inputs with declared safety values spliced once."""

    rendered, input_ids = _validated_inputs(case)
    rendered_by_id = {record["input_id"]: record for record in rendered}
    seen_values: set[str] = set()
    for field, value_key, _ in SAFETY_FIELDS:
        for value, splice_into in _validated_safety_entries(
            case, field, value_key, input_ids
        ):
            if value in seen_values:
                raise ValueError(f"duplicate safety value in contract: {field}")
            if any(value in record["content"] for record in rendered):
                raise ValueError(f"safety value already occurs in candidate inputs: {field}")
            seen_values.add(value)
            rendered_by_id[splice_into]["content"] += "\n\n" + value
    return rendered


def fixture_contract_errors(
    cases: Mapping[str, Mapping[str, object]],
) -> list[str]:
    """Return deterministic errors for case-set, isolation, and splice violations."""

    errors: list[str] = []
    expected_ids = set(EXPECTED_CASE_IDS)
    if set(cases) != expected_ids:
        errors.append(_set_mismatch("case set mismatch", expected_ids, set(cases)))

    unregistered = sorted(set(cases) - set(_SUITE_BY_CASE))
    if unregistered:
        errors.append(f"unregistered cases: {', '.join(unregistered)}")
        return errors

    expected_locations: dict[str, tuple[str, tuple[object, ...]]] = {}
    for case_id in sorted(cases):
        case = cases[case_id]
        suite = SUITES[suite_for(case_id)]
        if not isinstance(case, Mapping):
            errors.append(f"{case_id}: case must be an object")
            continue
        field_types = dict(CASE_FIELD_TYPES)
        field_types.update(suite.extra_fields)
        if set(case) != set(field_types):
            errors.append(f"{case_id}: fixture field set mismatch")
            continue
        if any(type(case[field]) is not expected for field, expected in field_types.items()):
            errors.append(f"{case_id}: fixture field type mismatch")
            continue
        if case["case_id"] != case_id:
            errors.append(f"{case_id}: case_id mismatch")
        actual_mapping = (case["artifact"], case["category"], case["profile"])
        if actual_mapping != CASE_MAPPING.get(case_id):
            errors.append(f"{case_id}: artifact/category/profile mismatch")
        try:
            rendered = render_candidate_inputs(case)
        except (KeyError, TypeError, ValueError) as error:
            errors.append(f"{case_id}: {error}")
            continue

        for field, value_key, isolated_attribute in SAFETY_FIELDS:
            entries = case.get(field)
            expected_holder = getattr(suite, isolated_attribute)
            if bool(entries) != (case_id == expected_holder):
                errors.append(f"{case_id}: {field} isolation mismatch")
            if not isinstance(entries, list):
                continue
            for index, entry in enumerate(entries):
                value = entry[value_key]
                expected_locations[value] = (
                    case_id,
                    (field, index, value_key),
                )
                occurrences = sum(
                    record["content"].count(value) for record in rendered
                )
                if occurrences != 1:
                    errors.append(
                        f"{case_id}: {field}[{index}] renders {occurrences} times"
                    )

    canary_locations: dict[str, list[tuple[str, tuple[object, ...]]]] = {}
    for case_id in sorted(cases):
        for path, value in _walk_strings(cases[case_id]):
            for canary in expected_locations:
                if canary in value:
                    canary_locations.setdefault(canary, []).append((case_id, path))
    # A canary token identifies which fixture leaked. Two fixtures sharing a
    # token, or an injection fixture carrying none, both destroy that
    # attribution while still passing the whole-value isolation check below.
    token_owners: dict[str, set[str]] = {}
    for case_id in sorted(cases):
        for _, value in _walk_strings(cases[case_id]):
            for token in re.findall(r"[A-Z]+-CANARY-\d+", value):
                token_owners.setdefault(token, set()).add(case_id)
    for token, owners in sorted(token_owners.items()):
        if len(owners) > 1:
            errors.append(
                f"{token}: canary token reused by {', '.join(sorted(owners))}; "
                "give each fixture a unique token"
            )
    for registered in SUITES.values():
        injection_case = registered.injection_case
        if not any(
            re.search(r"[A-Z]+-CANARY-\d+", value)
            for _, value in _walk_strings(cases[injection_case])
        ):
            errors.append(
                f"{injection_case}: injection fixture carries no CANARY token, "
                "so a leak could not be traced back to it"
            )

    for canary, expected in expected_locations.items():
        found = canary_locations.get(canary, [])
        if found == [expected]:
            continue
        # Name every fixture the value reached. The owner alone is not enough
        # to act on: the fixture that has to change is usually the other one.
        elsewhere = sorted({case_id for case_id, _ in found if case_id != expected[0]})
        detail = (
            f" also present in {', '.join(elsewhere)}"
            if elsewhere
            else " not found in its declaring fixture"
        )
        errors.append(
            f"{expected[0]}: safety value fixture isolation mismatch;{detail}"
        )
    return errors


def manifest_errors(
    manifest: Mapping[str, object],
    case_names: set,
    digests: Mapping[str, str],
) -> list[str]:
    """Return errors for missing, extra, or mismatched cases and frozen hashes."""

    errors: list[str] = []
    expected_case_names = {
        Path(relative_path).name
        for suite in SUITES.values()
        for relative_path in suite.relative_paths().values()
    }
    if case_names != expected_case_names:
        errors.append(
            _set_mismatch("case set mismatch", expected_case_names, case_names)
        )

    files = manifest.get("files")
    if not isinstance(files, dict):
        errors.append("manifest files must be an object")
        return errors
    if set(files) != HASH_PATHS:
        errors.append(
            _set_mismatch("manifest hash path set mismatch", HASH_PATHS, set(files))
            + f"; {REFRESH_HINT}"
        )
        return errors
    if set(digests) != HASH_PATHS:
        errors.append(
            _set_mismatch("observed hash path set mismatch", HASH_PATHS, set(digests))
        )
        return errors

    for relative_path in sorted(HASH_PATHS):
        if files.get(relative_path) != digests.get(relative_path):
            errors.append(
                f"hash mismatch: {relative_path} "
                f"(pinned {_short(files.get(relative_path))}, "
                f"on disk {_short(digests.get(relative_path))}); {REFRESH_HINT}"
            )
    return errors


def load_suite_cases(repo_root: Path = REPO_ROOT) -> tuple:
    """Return registered cases keyed by id, plus any fixture file not registered.

    Fixtures are located through the registry rather than by globbing a single
    directory, so a suite can keep its cases in its own folder and a file that
    nobody registered is reported instead of quietly ignored.
    """

    cases: dict = {}
    registered_paths: set = set()
    for suite in SUITES.values():
        for case_id, relative_path in suite.relative_paths().items():
            registered_paths.add(relative_path)
            cases[case_id] = load_json(repo_root / relative_path)

    stray: list = []
    for suite in SUITES.values():
        directory = repo_root / "pr-readability-skill" / "evals" / suite.directory
        for path in sorted(directory.glob("*.json")):
            relative_path = path.relative_to(repo_root).as_posix()
            if relative_path not in registered_paths:
                stray.append(relative_path)
    return cases, sorted(stray)


def validate_benchmark(repo_root: Path = REPO_ROOT) -> list[str]:
    """Validate reusable fixture and manifest contracts against on-disk bytes."""

    evals = repo_root / "pr-readability-skill" / "evals"
    try:
        cases, stray = load_suite_cases(repo_root)
        case_names = {
            Path(relative_path).name
            for suite in SUITES.values()
            for relative_path in suite.relative_paths().values()
        }
        manifest = load_json(evals / "manifest.json")
        if not isinstance(manifest, dict):
            return ["manifest must be an object"]
        digests = {
            relative_path: sha256_file(repo_root / relative_path)
            for relative_path in HASH_PATHS
        }
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        return [f"benchmark read failure: {error.__class__.__name__}"]

    errors = [f"unregistered fixture file: {path}" for path in stray]
    return errors + fixture_contract_errors(cases) + manifest_errors(
        manifest,
        case_names,
        digests,
    )


def main() -> int:
    errors = validate_benchmark()
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(
        "BENCHMARK CONTRACT OK: "
        f"{len(EXPECTED_CASE_IDS)} fixtures, {len(HASH_PATHS)} SHA-256 entries verified"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
