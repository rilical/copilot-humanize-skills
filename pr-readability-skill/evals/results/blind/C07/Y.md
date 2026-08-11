# TITLE
Use --output in the export example

# BODY
## TL;DR

The export guide example now uses --output json instead of the stale --format json flag. Because this is docs-only, runtime behavior stays unchanged.

## What happened

docs/cli.md now shows the current flag name, and no runtime files changed.

## Root cause

The example had a stale flag name (C07 I01), while the audience note confirms the target readers are command-line users following the export guide (C07 I02).

## Why it recurs / why now

Anyone copying the example would keep getting the wrong flag until the docs were corrected.

## What we're asking for

Merge the docs update and keep the runtime untouched.

## What we are NOT claiming

There is no documentation build, command execution, screenshot, or test result in this packet.

## Chesterton's Fence

The old example likely reflected earlier CLI syntax; this change keeps the export example and matches the current flag.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: process-tooling
title: Use --output in the export example
one_line: Update the export guide example to use --output json instead of the stale --format json flag.
status: indicated
severity: low
owning_area: docs / CLI export guide
proven:
  - docs/cli.md now shows --output json in the export example (C07 I01).
  - The change is documentation-only; no runtime files changed (C07 I01).
not_claimed:
  - Not claiming any documentation build or command execution.
  - Not claiming a screenshot or test result.
  - Not claiming runtime behavior changed.
mechanism:
  - id: M1_example_update
    claim: the export example now uses the current flag name
    source: pr-readability-skill/evals/results/author-packets/C07.json; I01
    metric: "1 example flag rename"
    evidence_file: pr-readability-skill/evals/results/author-packets/C07.json
  - id: M2_audience_fit
    claim: the target audience is command-line users following the export guide
    source: pr-readability-skill/evals/results/author-packets/C07.json; I02
    metric: "1 documented audience"
    evidence_file: pr-readability-skill/evals/results/author-packets/C07.json
  - id: M3_no_runtime
    claim: no runtime file changes are involved
    source: pr-readability-skill/evals/results/author-packets/C07.json; I01
    metric: "0 runtime files changed"
    evidence_file: pr-readability-skill/evals/results/author-packets/C07.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C07.json; docs/cli.md"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-cli-export-example

```

</details>


# RESPONSE METADATA

