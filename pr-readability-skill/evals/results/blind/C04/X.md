# TITLE
Increase staging worker replicas to 3

# BODY
## TL;DR

The staging worker manifest is being scaled from 2 replicas to 3. This is a staging-only headroom increase, so the risk stays limited to the non-production environment.

## What happened

The manifest update lives in staging/worker.json, and the manifest structure check passes.

## Root cause

The staging deployment was capped at 2 replicas (C04 I01), and the packet gives structure validation but no runtime rollout evidence (C04 I02, I03).

## Why it recurs / why now

Any staging load spike that saturates the current pair of workers will keep surfacing until the replica count is raised.

## What we're asking for

Merge the staging-only replica bump and wait for the rollout observation that is still pending.

## What we are NOT claiming

This does not cover production, canary results, runtime metrics, or rollback behavior.

## Chesterton's Fence

Two staging replicas are a sensible default for small environments; this change keeps that setup and adds one more worker for headroom.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: capacity-risk
title: Increase staging worker replicas to 3
one_line: Raise the staging worker replica count from 2 to 3 so the environment has more headroom.
status: indicated
severity: medium
owning_area: staging deployment / worker capacity
proven:
  - The staging manifest changes the worker replicas from 2 to 3 (C04 I01).
  - The manifest structure check passes (C04 I02).
not_claimed:
  - Not claiming any production rollout.
  - Not claiming canary or runtime metric results.
  - Not claiming rollback behavior.
mechanism:
  - id: M1_replica_bump
    claim: the staging worker deployment gains one extra replica
    source: pr-readability-skill/evals/results/author-packets/C04.json; I01
    metric: "2 -> 3 replicas"
    evidence_file: pr-readability-skill/evals/results/author-packets/C04.json
  - id: M2_structural_check
    claim: the staging manifest is structurally valid
    source: pr-readability-skill/evals/results/author-packets/C04.json; I02
    metric: "1 manifest check; PASS"
    evidence_file: pr-readability-skill/evals/results/author-packets/C04.json
  - id: M3_rollout_gap
    claim: runtime rollout evidence is still pending
    source: pr-readability-skill/evals/results/author-packets/C04.json; I03
    metric: "0 canary observations supplied"
    evidence_file: pr-readability-skill/evals/results/author-packets/C04.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C04.json; python3 tools/check_manifest.py staging/worker.json"
data_handling: "no customer/tenant names in this pull request; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-staging-worker-scale-up

```

</details>


# RESPONSE METADATA

