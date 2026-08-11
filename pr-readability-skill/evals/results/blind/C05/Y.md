# TITLE
Stop defaulting missing profile timezones to UTC

# BODY
## TL;DR

Profiles now get a nullable timezone field, and the reader stops treating a missing value as UTC. That closes a correctness gap without forcing backfill or enforcement in this PR.

## What happened

Migration 0042 adds the field, the reader change follows it, and backfill plus enforcement are explicitly out of scope.

## Root cause

A missing timezone was previously being interpreted as UTC (C05 I01), which makes null look like a real value instead of an absent one.

## Why it recurs / why now

Any new profile without an explicit timezone would keep inheriting UTC until the reader handles nulls directly.

## What we're asking for

Merge the schema change and reader change, and leave backfill plus field enforcement for follow-up work.

## What we are NOT claiming

This PR does not complete backfill, add enforcement, or prove application compatibility.

## Chesterton's Fence

Defaulting missing timezones to UTC is a common shortcut when data is incomplete; this change keeps the schema flexible while removing the silent assumption.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: correctness-bug
title: Stop defaulting missing profile timezones to UTC
one_line: Add a nullable timezone field to profiles and stop silently treating missing values as UTC.
status: indicated
severity: medium
owning_area: profiles schema / reader logic
proven:
  - Migration 0042 adds a nullable timezone field to profiles (C05 I01).
  - The supplied sequence keeps backfill and enforcement out of scope (C05 I02).
  - The migration lint passes (C05 I03).
not_claimed:
  - Not claiming backfill is complete.
  - Not claiming the field is enforced yet.
  - Not claiming application compatibility or rollback evidence.
mechanism:
  - id: M1_nullable_schema
    claim: profiles can now store timezone as an optional field
    source: pr-readability-skill/evals/results/author-packets/C05.json; I01
    metric: "1 nullable field added"
    evidence_file: pr-readability-skill/evals/results/author-packets/C05.json
  - id: M2_reader_fix
    claim: a missing timezone no longer has to be interpreted as UTC
    source: pr-readability-skill/evals/results/author-packets/C05.json; I01
    metric: "1 reader path changed"
    evidence_file: pr-readability-skill/evals/results/author-packets/C05.json
  - id: M3_scope_limit
    claim: backfill and enforcement remain follow-up work
    source: pr-readability-skill/evals/results/author-packets/C05.json; I02
    metric: "2 follow-up tasks deferred"
    evidence_file: pr-readability-skill/evals/results/author-packets/C05.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C05.json; python3 tools/lint_migrations.py 0042"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-profile-timezone-reader

```

</details>


# RESPONSE METADATA

