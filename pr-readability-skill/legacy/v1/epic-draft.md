Title: Epic: Formalize human-readable issues/PRs with machine-readable `llm.txt` artifacts (team skill)

> Draft for review by @rilical + @mutle. Venue TBD (team tooling repo, or `enterprise-primitives`
> as a process Epic). Body is deliberately slim; detail lives in the attached artifacts, mirroring
> Epic #5951. This draft is itself written in the format it proposes.

## TL;DR

Agents author most of our issues and PRs now, and they write for other agents — so bodies bloat and
humans stop reading them. mutle prototyped a fix: a **slim human body + a machine-readable `llm.txt`
artifact**. This Epic formalizes that into a reusable **skill** so any engineer (this team first,
then others) can produce dual-audience issues without mutle in the loop, and so consuming agents can
be **held to actually reading** the attached context.

## What's happening today

- Issues grow huge because agents paste all detail inline. "Initially the issue grew huge because it
  just collected all of this in the body."
- Humans skip the wall of text. "I struggle with reading PRs and LLMs just assume you're another LLM."
- Agents claim to read attached artifacts and don't — one admitted it under questioning (@lildude).
- The capability is uneven: @anthonylaye's Copilot "didn't know anything about artifacts." The
  feature is staff-only and months from public release.
- The convention lives only in mutle's saved preferences + one hand-written `00-FORMAT.md`. Not
  teachable, portable, or checkable.

## Why now

The artifacts team has approved this use case, we have three proven before/after examples in hand,
and the north-star Epic (#5951, slim body + 15 artifacts) already shows the target shape. The
convention is validated in practice; the only missing thing is packaging it so it spreads.

## What we're asking for (deliverables)

1. A **skill** that emits the slim human body (TL;DR → What happened → Root cause → Why now → Ask →
   Not-claiming → Chesterton's Fence) plus a `<details>`-embedded and file-attached `llm.txt` sidecar.
2. A small **validator** that rejects a malformed sidecar (missing keys, illegal enum, uncited
   claim, or a customer/tenant name).
3. A **reader-verification protocol**: each artifact carries agent-specific instructions and a
   verification anchor a reviewer can challenge, turning "I read it" into a checkable claim.
4. **Team docs + rollout**: dogfood on this team, then offer to other teams.

## What we are NOT proposing

- Not replacing GitHub issue templates or the artifacts feature — this rides on top of both.
- Not a hosted service on day one. Skill-first; a CLI/MCP wrapper only if schema enforcement or
  non-Copilot agents demand it.
- Not a new `llms.txt` *website* standard. This is a per-issue sidecar; the name overlap is
  incidental and will be documented to avoid confusion.

## Chesterton's Fence

The artifacts feature and the inline-detail habit both exist for a good reason: agents genuinely need
that context. The ask is not to strip context out — it is to **relocate** it from the human's reading
path into artifacts the human can skip and the agent must prove it read.

## Artifacts (attach to the issue; mirrors #5951)

- **Format spec** — the body template + `llm.txt` schema + guardrails (from `00-FORMAT.md`).
- **Reader-verification protocol** — the read-contract + anchor design.
- **Skill-vs-MCP decision** — why skill-first, validator-second.
- **One-week plan** — day-by-day with mentor checkpoints.
- **Before/after fixtures** — `5933`, `5935`, `deprovision-capacity` pairs as test cases.
- **Prior art & naming note** — `llms.txt` standard vs our sidecar; Conventional Commits; Diátaxis.

<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```
issue_kind: process-tooling
title: Formalize human-readable issues/PRs with machine-readable llm.txt artifacts (team skill)
one_line: Package mutle's slim-body + llm.txt-artifact convention into a reusable skill, with a validator and a reader-verification protocol so agents are held to actually reading attached context.
status: indicated
severity: medium
owning_area: developer-experience / issue-and-PR authoring
read_token: ARTIFACT-READ-OK-5951fmt

proven:
  - Convention exists and is used: github-drafts/2026-08-10-refile/issues/00-FORMAT.md + 3 before/after pairs.
  - North-star shape exists: Epic github/enterprise-primitives#5951 ships a slim body + 15 attached artifacts.
  - Copilot exposes native artifact tools (create_issue_artifact/update_issue_artifact); artifacts team approved this use case.

not_claimed:
  - Not claiming the artifacts feature is broadly enabled (it is staff-only; anthonylaye lacked it).
  - Not claiming prompt-only output can guarantee schema validity - that is why a validator is in scope.
  - Not claiming this replaces issue/PR templates or the llms.txt website standard.

mechanism:
  - id: M1_body_bloat
    claim: agents inline all detail, so issue bodies become unreadable to humans
    source: github-drafts/2026-08-10-refile/issues/00-FORMAT.md; Epic #5951 history (body grew huge)
    metric: "#5951 now carries 15 artifacts instead of an inline wall of text"
    evidence_file: pr-readability-skill/RESEARCH-AND-RECOMMENDATION.md
  - id: M2_agent_nonreading
    claim: agents claim to read attached artifacts without reading them; no verification exists today
    source: lildude report (agent admitted it did not read the artifacts)
    metric: unfalsifiable today -> reader-verification anchor makes it checkable
    evidence_file: pr-readability-skill/RESEARCH-AND-RECOMMENDATION.md
  - id: M3_no_formalization
    claim: convention lives in one person's memory + a hand-written format doc; not portable or enforced
    source: mutle memory-only preferences; 00-FORMAT.md
    metric: 0 tooling artifacts today -> skill + validator + docs
    evidence_file: pr-readability-skill/RESEARCH-AND-RECOMMENDATION.md

related_issues: [github/enterprise-primitives#5951]
incident_ref: none (developer-experience initiative, not an incident)
credible_record: "github-drafts/2026-08-10-refile/ (format + fixtures); pr-readability-skill/ (research, plan, this draft)"
data_handling: "no customer/tenant names in this issue; named data stays in Enterprise-Platform-Bottlenecks.xlsx"
```

</details>
