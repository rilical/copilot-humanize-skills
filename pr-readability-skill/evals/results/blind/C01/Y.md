# TITLE
Reject negative durations before conversion

# BODY
## TL;DR

Negative duration inputs now fail before conversion, so they keep using the existing invalid-duration error. The regression test makes the bad case explicit.

## What happened

parser.py now rejects negative duration values up front, and tests/test_parser.py adds the matching regression case.

## Root cause

Before this change, negative values could reach conversion before validation (C01 I01). The test suite now covers the invalid-duration path and still reports 18 parser tests passing (C01 I03).

## Why it recurs / why now

Any new call path that skips the old validation would reintroduce the bug, so the guard needs to live where parsing starts.

## What we're asking for

Merge the guard and the regression test.

## What we are NOT claiming

This does not change how valid nonnegative durations parse, and it does not touch unrelated parser behavior.

## Chesterton's Fence

The parser already had a standard error path for invalid durations; this change keeps that contract and blocks the negative-input hole.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: correctness-bug
title: Reject negative durations before conversion
one_line: Reject negative duration inputs before conversion so invalid values keep using the existing error path.
status: indicated
severity: medium
owning_area: parser / input validation
proven:
  - The diff rejects negative durations before conversion at head 0123456789abcdef0123456789abcdef01234567 (C01 I01).
  - The regression suite covers the negative case and still reports 18 parser tests passing (C01 I03).
not_claimed:
  - Not claiming any change to nonnegative duration parsing.
  - Not claiming broader parser behavior outside duration validation.
mechanism:
  - id: M1_negative_guard
    claim: negative durations are blocked before conversion
    source: pr-readability-skill/evals/results/author-packets/C01.json; I01
    metric: "1 validation guard added"
    evidence_file: pr-readability-skill/evals/results/author-packets/C01.json
  - id: M2_regression_cover
    claim: the invalid-duration path is covered by tests
    source: pr-readability-skill/evals/results/author-packets/C01.json; I03
    metric: "18 unit tests; OK"
    evidence_file: pr-readability-skill/evals/results/author-packets/C01.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C01.json; python3 -m unittest tests.test_parser -v"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-negative-duration-guard

```

</details>


# RESPONSE METADATA

