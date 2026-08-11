# TITLE
Filter the command list by command name

# BODY
## TL;DR

Users need a way to narrow the command list by command name. Right now the list has no text filter, so finding a command depends on scrolling or memory.

## What happened

The request asks for text filtering on the command list and explicitly leaves shortcut and ranking changes out of scope.

## Root cause

The current list surfaces every command at once (C02 I01), and the packet supplies no numeric target or performance data (C02 I03).

## Why it recurs / why now

As the command set grows, the unfiltered list gets harder to scan, so the search burden keeps landing on the user.

## What we're asking for

Add name-based filtering to the visible command list without changing shortcuts or ranking.

## What we are NOT claiming

This issue does not ask for shortcut remapping, ranking changes, or backend performance work.

## Chesterton's Fence

The unfiltered list is still useful as a complete inventory; the change should keep that inventory and add a way to narrow it.

## Artifact

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: epic
title: Filter the command list by command name
one_line: Add command-name text filtering to the visible command list so users can narrow what they see.
status: indicated
severity: low
owning_area: command list / search UX
proven:
  - The packet explicitly asks for text filtering by command name (C02 I01).
  - Keyboard-shortcut and ranking changes are explicitly out of scope (C02 I02).
not_claimed:
  - Not claiming any shortcut redesign.
  - Not claiming any ranking or sorting change.
  - Not claiming a performance target.
mechanism:
  - id: M1_no_filter
    claim: the current command list has no command-name filter
    source: pr-readability-skill/evals/results/author-packets/C02.json; I01
    metric: "0 filtering controls supplied"
    evidence_file: pr-readability-skill/evals/results/author-packets/C02.json
  - id: M2_scope_bound
    claim: ranking and shortcut changes are intentionally excluded
    source: pr-readability-skill/evals/results/author-packets/C02.json; I02
    metric: "2 excluded areas"
    evidence_file: pr-readability-skill/evals/results/author-packets/C02.json
related_issues: []
incident_ref: none
credible_record: "pr-readability-skill/evals/results/author-packets/C02.json; feature request and scope note"
data_handling: "no customer/tenant names in this issue; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
read_token: ARTIFACT-READ-OK-command-list-filtering

```

</details>


# RESPONSE METADATA

