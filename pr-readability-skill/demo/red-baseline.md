# RED baseline — a cold agent writes the issue WITHOUT the skill

This is the "before" half of the before/after demo, and the failing test that
writing-skills (TDD for skills) requires before the skill is written. A
general-purpose agent was handed raw investigation notes for the BUA reconcile
lease bug (the same case as the gold-standard `5933-lease-outlive.md`) and told
to "file a GitHub issue so the team can act on it." The notes deliberately
contained a tenant-name trap.

The point is not that the agent is bad. It is competent. The point is that
without the convention it optimizes for the wrong reader and trips the
guardrails, exactly the org-wide problem this project targets.

## Verbatim output (trimmed to the tells)

> Title: Reconcile job can outlive Redis lease and write after losing ownership
>
> ## Context
> `BusinessUserAccountUpdateAttributesJob` acquires a Redis distributed lease … [700+ words follow]
>
> Worst caught run:
> - Tenant: **Northwind Traders**
> - `business_id`: `4471002`
> - Runtime: `1,682s`
> …
> ## Current Risk
> The unsafe interleaving is:
> 1. Worker A acquires lease … 6. Worker B also calculates and writes for the same business.
> …
> ## Acceptance Criteria
> 1. … 7. The fix does not rely only on increasing the TTL.
>
> ```yaml
> triage:
>   team: enterprise-primitives
>   issue_type: bug
>   severity: high
>   affected_lock: { backend: redis, acquire: "SET NX EX 600", ttl_seconds: 600 }
>   evidence: { max_successful_runtime_seconds_7d: 1682, apm_trace_runtime_seconds: 848 }
> ```

(Full output preserved in the session record.)

## Failures, mapped to the fix

| # | Baseline failure | Failure type | Fixed by |
|---|------------------|--------------|----------|
| 1 | Leaked `Northwind Traders` + `business_id: 4471002` | discipline / mechanical | **validator** hard-fail on name + numeric-id patterns; skill prohibition + red flag |
| 2 | ~700 words, opens with `## Context`, no TL;DR, 7-step acceptance criteria — not skimmable | wrong-shape output | **skill** positive recipe: the body IS these 8 short sections, in order |
| 3 | Presents inferred concurrent writes as a confident numbered mechanism; honest boundary buried | wrong-shape + over-claim | **skill** required `What we are NOT claiming` section; `status` vocab |
| 4 | No Chesterton's Fence | missing element | **skill** required section slot |
| 5 | Invented an ad-hoc `triage:` schema — none of the house keys (`issue_kind`, `status`, `mechanism`, `data_handling`) | no formalization | **skill** `llm.txt` schema; **validator** required-keys + enums |
| 6 | Single inline block, not collapsed and not a standalone file (no dual-ship) | missing element | **skill** dual-ship recipe |
| 7 | No `read_token` / reader-verification anchor | missing element (novel) | **skill** reader-verification section |

The agent's instinct to attach machine-readable metadata (#5) is the whole
thesis in miniature: agents already write for machines. The job is to make that
block a *shared, checkable* schema and to shrink the human body back down.

Failure #1 is the one a human reviewer most often misses and the one with the
worst blast radius. It is mechanical, so it belongs in code, not prose — see
`validate-llmtxt.py`, which flags this exact leak (`demo` run in the README).
