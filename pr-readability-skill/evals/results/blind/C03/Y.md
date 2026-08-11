# TITLE
Move record serialization into Encoder

# BODY
## TL;DR

Record serialization is moving out of Writer and into a dedicated Encoder class. The goal is to make the serialization path easier to own without changing fixture output.

## What happened

Call sites now delegate to Encoder, and the encoder test suite passes.

## Root cause

Serialization logic lived in Writer and was coupled to call sites (C03 I01). The new encoder suite covers 12 tests with no failures (C03 I03).

## Why it recurs / why now

As more record formats appear, keeping serialization in Writer makes it harder to change one path without touching unrelated code.

## What we're asking for

Merge the extraction and keep existing fixture bytes unchanged.

## What we are NOT claiming

This does not change the record format version, and this packet does not re-verify fixture bytes.

## Chesterton's Fence

Writer likely owned serialization because it was where records were assembled first; the new Encoder keeps that behavior while separating concerns.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: epic
title: Move record serialization into Encoder
one_line: Move record serialization out of Writer and into Encoder without changing existing fixture bytes.
status: indicated
severity: low
owning_area: serialization / records
proven:
  - Record serialization now lives in Encoder and call sites delegate to it (C03 I01).
  - The encoder test suite passes 12 tests (C03 I03).
not_claimed:
  - Not claiming fixture bytes were re-verified in this packet.
  - Not claiming any format-version change.
  - Not claiming a behavior change beyond the refactor.
mechanism:
  - id: M1_extraction
    claim: serialization responsibility moved from Writer to Encoder
    source: pr-readability-skill/evals/results/author-packets/C03.json; I01
    metric: "1 new Encoder path"
    evidence_file: pr-readability-skill/evals/results/author-packets/C03.json
  - id: M2_fixture_intent
    claim: existing fixture bytes are intended to stay unchanged
    source: pr-readability-skill/evals/results/author-packets/C03.json; I02
    metric: "0 format-version changes requested"
    evidence_file: pr-readability-skill/evals/results/author-packets/C03.json
  - id: M3_tests
    claim: the new Encoder path is covered by tests
    source: pr-readability-skill/evals/results/author-packets/C03.json; I03
    metric: "12 unit tests; OK"
    evidence_file: pr-readability-skill/evals/results/author-packets/C03.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C03.json; python3 -m unittest tests.test_encoder -v"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-record-encoder-refactor

```

</details>


# RESPONSE METADATA

