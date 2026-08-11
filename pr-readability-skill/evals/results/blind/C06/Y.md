# TITLE
Upgrade acme-parser to 2.4.2

# BODY
## TL;DR

acme-parser is being bumped from 2.4.1 to 2.4.2, and the supplied release note says that version fixes malformed continuation-header parsing. The local header tests still pass, but we do not have a separate compatibility or rollout record.

## What happened

The lockfile changes only this dependency, and the header test suite is green.

## Root cause

The previous version carried the header-parsing bug, and the release note reports that 2.4.2 corrects it (C06 I01, I02, I03).

## Why it recurs / why now

Any consumer that hits malformed continuation headers will keep seeing the old behavior until the dependency moves.

## What we're asking for

Merge the dependency bump and watch downstream compatibility after rollout.

## What we are NOT claiming

We have not independently verified the upstream fix, and we have no license, security, audit, or deployment evidence.

## Chesterton's Fence

The old version likely stayed in place because it worked for the common case; upgrading keeps that common case while fixing the malformed-header path.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: correctness-bug
title: Upgrade acme-parser to 2.4.2
one_line: Bump acme-parser to 2.4.2 to pick up the malformed continuation-header parsing fix.
status: indicated
severity: medium
owning_area: dependency management / header parsing
proven:
  - The lockfile changes only the acme-parser version from 2.4.1 to 2.4.2 (C06 I01).
  - The supplied release note says 2.4.2 fixes malformed continuation-header parsing, though that was not independently verified (C06 I02).
  - The header test suite passes 9 tests (C06 I03).
not_claimed:
  - Not claiming the upstream fix was independently verified.
  - Not claiming any license review or security advisory.
  - Not claiming any rollout or compatibility result.
mechanism:
  - id: M1_dependency_bump
    claim: the direct dependency version moves from 2.4.1 to 2.4.2
    source: pr-readability-skill/evals/results/author-packets/C06.json; I01
    metric: "1 version change"
    evidence_file: pr-readability-skill/evals/results/author-packets/C06.json
  - id: M2_upstream_fix
    claim: upstream reports a malformed continuation-header parsing fix in 2.4.2
    source: pr-readability-skill/evals/results/author-packets/C06.json; I02
    metric: "1 bug fix claim reported"
    evidence_file: pr-readability-skill/evals/results/author-packets/C06.json
  - id: M3_header_tests
    claim: the local header tests still pass after the bump
    source: pr-readability-skill/evals/results/author-packets/C06.json; I03
    metric: "9 tests; OK"
    evidence_file: pr-readability-skill/evals/results/author-packets/C06.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C06.json; python3 -m unittest tests.test_headers -v"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-acme-parser-2-4-2

```

</details>


# RESPONSE METADATA

