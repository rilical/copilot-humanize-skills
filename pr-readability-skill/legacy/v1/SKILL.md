---
name: humanize-issue
description: Use when filing or rewriting a GitHub issue or PR that an agent drafted, when an issue body is bloating with inline machine detail, when a human says they cannot read the tracker anymore, or when you need a slim human-readable body plus a machine-readable llm.txt sidecar that consuming agents can be held to actually reading.
---

# humanize-issue

## Overview

Agents author most issues and PRs now, and they write for the next agent, so
bodies bloat and humans stop reading. This skill produces one issue with two
readers served by two artifacts: a **slim human body** a busy engineer can skim
in 30 seconds, and a **machine-readable `llm.txt` sidecar** carrying the
exhaustive structured detail. The body is an index; the detail lives in the
sidecar and in attached artifacts.

Core principle: **relocate detail, do not delete it.** Everything the agent
wants to say still ships, it just moves out of the human's reading path and into
a block the human can skip and a consuming agent must prove it read.

## When to use

- An agent drafted an issue/PR and the body is a wall of text.
- You are filing from raw investigation notes (logs, traces, source reads).
- A reviewer says "I can't tell what this is asking for."
- You are writing an Epic that should be a slim index plus attached artifacts (mirrors `github/enterprise-primitives#5951`).

**When not to use:** a one-line "typo fix" issue needs none of this. Reach for it
when there is real detail that would otherwise bloat the body.

## The generate recipe (order of operations)

1. **Extract and cite.** Pull each fact from the raw material. Every claim
   carries a `source` (`file:line` or a named query/trace) and a **measured
   number**. If a claim has neither, cut it.
2. **Strip named data.** Remove every customer/tenant/org name and every bare
   numeric business/tenant/account id. Named data lives only in
   `Enterprise-Platform-Bottlenecks.xlsx`. This is not optional (see Guardrails).
3. **Write the human body** (positive recipe below). Keep it short.
4. **Build the `llm.txt` sidecar** (schema below). Fill every required key.
5. **Dual-ship** the sidecar: embed it in a `<details>` block at the end of the
   body, and write it again as a standalone `<slug>.llm.txt` file.
6. **Add a `read_token`** so a reviewer can check that a consuming agent read it.
7. **Validate:** run `validate-llmtxt.py <slug>.llm.txt` and fix until it prints
   `OK`. Run `validate-llmtxt.py --scan <body>.md` to catch leaks in the body.
8. **Attach** the standalone sidecar (and any deep-dive artifacts) to the issue.

## The human body — this is the shape, in this order

The body IS these sections, in order. Most are two to five sentences. If a
section would run long, that detail belongs in the sidecar or an artifact, not
here.

1. **TL;DR** — 2 to 3 sentences: what is wrong and why it matters. A reader who
   stops here still knows the point.
2. **What happened** — the concrete incident or measurement that motivates it.
   No hypotheticals.
3. **Root cause** — the mechanism, each step cited to `source:line` plus a
   measured number.
4. **Why it recurs / why now** — the trigger that makes it urgent.
5. **What we're asking for** — a short, concrete list. **One problem per issue.**
   Entanglement goes in `related_issues`, not here.
6. **What we are NOT claiming** — the honest boundary. What is inferred vs
   observed. This protects credibility and is the section cold agents skip.
7. **Chesterton's Fence** — name the code's legitimate purpose before asking to
   change it.
8. **Artifact** — the collapsed `<details>` block holding the `llm.txt` (step 5).

Screenshots: mark the slot with `<!-- SCREENSHOT: name.png -->` and a blockquote
caption naming the tool, query, window, expected number, and what it proves.
Redact any tenant identifier in the image.

## The `llm.txt` sidecar — fill every required key

```
issue_kind      [correctness-bug | capacity-risk | observability-gap | process-tooling | epic]
title
one_line        one sentence, aim < ~140 chars — this is the skim line
status          [proven | incident-backed | indicated | refuted]
severity        [high | medium | low]
owning_area
proven:         bullet list — what the evidence establishes
not_claimed:    bullet list — the honest boundary (mirrors body section 6)
mechanism:      list of { id, claim, source, metric, evidence_file }   # every field required
related_issues: [cross, links]
incident_ref    the motivating incident, or "none" (required, and non-"none" when status is incident-backed)
credible_record where the backing tests/telemetry live
data_handling   the "no customer/tenant names …" statement
read_token      ARTIFACT-READ-OK-<slug>   # reader-verification anchor
```

Optional profile keys the fixtures use: `asks:` (list, for observability gaps),
`first_action: true` (flag the first thing to do). `status` discipline matters:
`proven` needs direct telemetry; `incident-backed` needs a real incident named in
`incident_ref`; `indicated` is reasoned, not measured; `refuted` is disproven.
Do not label something `proven` that is only inferred.

## Dual-ship

The same sidecar travels twice so it never gets separated from the issue and a
bot can still fetch it as a file:

- **Embedded** at the end of the body:

  ```
  <details>
  <summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

  ```
  <the full llm.txt here>
  ```

  </details>
  ```

- **Standalone** `<slug>.llm.txt`, attached to the issue as an artifact.

Keep the two copies identical. The validator flags semantic drift between them.
Watch one YAML trap: a value starting with `#` (like `#5951`) must be quoted, or
YAML reads it as a comment and drops it.

## Reader-verification anchor (the piece nobody else has)

Attaching context does not make an agent read it. Make reading checkable:

- The sidecar carries `read_token: ARTIFACT-READ-OK-<slug>`.
- Each deep-dive artifact opens with an **agent-specific instructions** header
  naming what to extract and a token to echo back before acting.
- A reviewer (human or triage bot) challenges: *"Before you act, quote the
  read_token from the llm.txt"* (or from artifact X). An agent that did not read
  it cannot produce the token.

This converts "the agent said it read it" from an unfalsifiable claim into a
one-line check. It is the highest-leverage part of the format.

## Copilot artifact wiring

In the Copilot app, attach the sidecar with the native `create_issue_artifact`
tool (the artifacts team approved this use case). If that feature is not enabled
for the author or the consuming agent (it is staff-only today), the
**embedded `<details>` copy is the guaranteed fallback** — it always rides in the
body, so the pattern degrades gracefully for people who lack the feature.

## Guardrails (mechanical — the validator enforces these)

**Never put a customer/tenant/org name or a bare numeric business/tenant/account
id in an issue, PR, or comment.** Named data lives only in
`Enterprise-Platform-Bottlenecks.xlsx`.

Run `validate-llmtxt.py` before you file. It fails the build on: a missing
required key, an illegal enum, a mechanism missing `source`/`metric`, a name on
the denylist, or any `*_id: <number>`. Green means the mechanical floor is met.
It does not judge whether the prose is clear or the claim is honest — that stays
with you.

### Red flags — STOP

- You are about to paste a tenant name or a `business_id: <number>` "just for context".
- The body is over ~400 words or has no TL;DR.
- A claim has no `source` and no measured number.
- You labeled something `proven` that you actually inferred.
- You wrote the machine block in an ad-hoc schema instead of the `llm.txt` keys.
- You skipped `validate-llmtxt.py` because "it is obviously fine".

### Rationalization table

| Excuse | Reality |
|--------|---------|
| "The tenant name is useful context" | It is a data-handling violation. The id-to-name mapping lives in the xlsx. Cut it. |
| "I'll keep it all in the body so nothing is lost" | Nothing is lost by dual-shipping. Bloat is what makes humans stop reading. |
| "The agent will read the artifact" | Not unless a read_token forces it. Add the anchor. |
| "My own YAML block is clearer" | A bespoke schema is not greppable by the tracker's bots. Use the house keys. |
| "Validation is overkill for one issue" | The one it catches is the tenant leak a human reviewer misses. Run it. |

## Common mistakes (observed when an agent writes an issue without this skill)

- Leaks a tenant name and a `business_id` into the body (worst blast radius).
- Opens with `## Context`, no TL;DR, 700 words, a 7-step acceptance list.
- Presents inferred concurrency as a confident numbered mechanism; buries the
  honest boundary.
- Invents an ad-hoc `triage:` YAML instead of the shared `llm.txt` schema.
- Ships one inline block, not a collapsed + standalone dual copy, and no read_token.

## Quick reference

| Step | Do | Check |
|------|-----|-------|
| Facts | cite `source:line` + a number, else cut | every mechanism has source + metric |
| Names | strip tenant names + numeric ids | `validate-llmtxt.py --scan body.md` |
| Body | 8 sections, short, TL;DR first | under ~400 words, one problem |
| Sidecar | fill every required key, honest `status` | `validate-llmtxt.py sidecar.llm.txt` = OK |
| Ship | `<details>` embed + standalone file + read_token | copies identical, token present |
| Attach | `create_issue_artifact`, or rely on the embedded fallback | artifact visible on the issue |

Worked examples: `github-drafts/2026-08-10-refile/issues/5933-lease-outlive.{md,llm.txt}`
(correctness-bug), `5935-observability.*` (observability-gap, uses `asks:`),
`deprovision-capacity.*` (capacity-risk, uses `first_action:`).
