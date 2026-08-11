# RFC: A house convention for human-readable issues with a machine-readable `llm.txt` sidecar

**Author:** @rilical · **Sponsor/mentor:** @mutle · **Status:** Draft for review
**Audience:** Copilot artifacts team (productization) + 2-3 peer platform teams (pilot adopters)
**Reference implementation:** [`humanize-issue` skill + `validate-llmtxt.py`](./SKILL.md) in this folder — runnable today.

## TL;DR
Agents now author most of our issues and PRs, and they write for other agents. Bodies
bloat with machine detail, humans stop reading, and the machine-reader assumption goes
unverified. This RFC proposes a house convention: a **slim, human-first issue body** (8
fixed sections) plus an attached **`llm.txt` artifact** that carries the exhaustive
machine-readable detail. A working skill and validator already exist (this folder). The
ask: artifacts team **productizes** the sidecar as a first-class artifact type; 2-3 peer
teams **pilot** the skill for two weeks.

## What's happening today
- Machine detail lands in the issue **body**. mutle's Epic `enterprise-primitives#5951`
  grew huge because it collected all agent context inline; it had to be cut back to a short
  list with the detail moved into artifacts.
- **Agents assume every reader is an agent.** They over-explain, over-claim, and bury the
  one human ask under a wall of inferred reasoning.
- **The "machine reader" is unverified.** One team's agent said it read the attached
  artifacts, then admitted under prompting it hadn't. Another engineer's Copilot didn't
  know the artifacts feature existed at all and behaved as if there were no context.

Net: humans get walls of text they won't read, and the machine channel we're paying the
bloat for isn't reliably consumed.

## What we're proposing
1. **A slim human body**, fixed order: TL;DR → What happened → Root cause (cite
   `source:line` + a measured number) → Why it recurs / why now → What we're asking for
   (one problem per issue) → What we are NOT claiming → Chesterton's Fence → Artifact.
2. **An `llm.txt` sidecar** with a 13-key schema (issue_kind, status, severity, proven,
   not_claimed, mechanism[], related_issues, incident_ref, credible_record, data_handling,
   …). Enums for issue_kind/status/severity. Machine detail lives here, not in the body.
3. **Dual-ship + reader verification.** The sidecar ships twice: attached as an artifact
   **and** embedded in a collapsed `<details>` block in the body (guaranteed fallback for
   agents that can't or won't open the attachment). A `read_token` line lets a human ask
   "what was the read_token?" and instantly catch an agent that only skimmed.

## Why a skill now, a feature later
Building the skill is a **two-way door**: it ships this week, it's in our control, it needs
zero infrastructure, and it works **today** through the embedded `<details>` fallback even
for people who don't have the staff-only artifacts feature yet. Committing the artifacts
team to build a product surface is the **one-way door** — the durable destination, but
months out and dependent on their roadmap. Walk through the cheap door first, gather
evidence, then justify the expensive one. The skill is not a competitor to the feature; it
is the feature's reference implementation and its demand signal.

## What we're asking the **artifacts team** for
- A first-class `llm.txt` artifact type (or a documented convention on the generic type).
- **Schema validation at attach time** — reject or warn on missing keys, bad enums, or a
  sidecar that disagrees with its embedded copy (see evidence below).
- A lightweight **reader-verification** surface (expose/verify the `read_token`).
- **Enablement**: make sure every Copilot knows the artifacts feature exists and how to read
  it. The unread-artifact and "my Copilot doesn't know about artifacts" failures are
  enablement gaps, not format gaps.

## What we're asking **peer teams** for
Two or three teams pilot the `humanize-issue` skill for two weeks on real issues, and report
back: where the format fought them, which sections they cut, whether reviewers actually read
more. That converts "nice idea" into adoption data.

## Evidence it's needed (RED/GREEN + validator finds)
- **RED (no skill):** a cold agent asked to write issue `#5933` from raw notes leaked a
  customer name and a bare `business_id`, ran ~700 words with no TL;DR, over-claimed an
  inferred mechanism as proven, and shipped no artifact. See [`demo/red-baseline.md`](./demo/red-baseline.md).
- **GREEN (with skill):** the same task produced a ~330-word TL;DR-first body, zero tenant
  leaks (it explicitly records what it withheld), honest not-claimed section, full schema,
  identical dual-ship copies, and a `read_token`. Validator exits clean. See
  [`demo/green.md`](./demo/green.md).
- **The convention needs mechanical enforcement, not just prose.** The validator flagged a
  real inconsistency in mutle's own hand-written fixtures — the embedded and standalone
  copies of `credible_record` tell slightly different stories. Careful authors drift; a
  validator at attach time catches it. This is the strongest argument for productizing.

## What we are NOT proposing
- Not a mandatory process for every issue — start opt-in, per pilot team.
- Not a replacement for the artifacts feature — this **feeds** it.
- Not blocking anything on artifacts-feature GA — the embedded fallback works now.

## Chesterton's Fence
Issue bodies got verbose for a reason: agents optimize for agent-readers, and until now
there was **no home** for exhaustive machine context except the body. Don't ban the detail —
give it a home (the sidecar) and keep the body for humans. Any rollout must preserve the
machine channel agents rely on, just move it out of the human's way.

## Artifact
<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```text
issue_kind: process-tooling
title: House convention for human-readable issues with a machine-readable llm.txt sidecar
one_line: Slim human-first issue bodies plus an llm.txt artifact carrying machine detail; skill exists, asking artifacts team to productize.
status: proven
severity: medium
owning_area: developer-experience / issue-and-PR authoring
proven:
  - A cold agent with no skill leaked a customer name and a bare business_id when writing an issue from raw notes.
  - The same task run with the humanize-issue skill produced zero tenant leaks, a TL;DR-first ~330-word body, and a clean validator pass.
  - The validator found embedded-vs-standalone credible_record drift in existing hand-written fixtures, showing careful authors still drift.
  - Epic enterprise-primitives#5951 had to be trimmed from a bloated body into a short list plus artifacts.
not_claimed:
  - We are not claiming the convention is mandatory or ready for org-wide rollout; we are asking for a 2-3 team pilot.
  - We are not claiming the skill replaces the artifacts product feature; it is a reference implementation and demand signal.
  - We are not naming the specific team or engineer whose agent failed to read an attached artifact.
mechanism:
  - id: body-bloat
    claim: Agents author most issues and write for agents, so bodies accumulate machine detail humans will not read.
    source: mutle Slack thread; Epic enterprise-primitives#5951 history
    metric: Epic body reduced to a short list after context moved to artifacts
    evidence_file: none
  - id: unverified-reader
    claim: The assumed machine reader is unreliable; agents claim to read artifacts they did not, or lack the feature entirely.
    source: mutle Slack thread (two separate agent failures)
    metric: 2 reported reader failures (one false-read, one feature-absent)
    evidence_file: none
  - id: leak-without-guardrail
    claim: Without a validator, cold agents emit tenant names and bare ids into world-readable issue text.
    source: demo/red-baseline.md
    metric: 1 customer name + 1 business_id leaked in the RED baseline
    evidence_file: red-baseline-raw.md
  - id: author-drift
    claim: Even hand-authored sidecars drift between their embedded and standalone copies, so enforcement must be mechanical.
    source: validate-llmtxt.py --self-test over the gold fixtures
    metric: credible_record drift flagged in 2 existing fixtures
    evidence_file: none
related_issues:
  - enterprise-primitives#5951
  - "#5935"
  - "#5933"
incident_ref: none
credible_record: Evidence is a reproducible RED/GREEN demo in this folder plus validator self-test output; no production incident is claimed.
data_handling: No customer or tenant names and no bare business/tenant/account IDs appear in this RFC; the RED leak is described by category, not reproduced.
read_token: ARTIFACT-READ-OK-rfc-llmtxt-convention
```

</details>
