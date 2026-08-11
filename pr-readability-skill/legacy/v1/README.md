# `humanize-issue` — human-readable issues with a machine-readable `llm.txt` sidecar

Agents author most of our issues and PRs, and they write for other agents. Bodies bloat with
machine detail, humans stop reading, and the "some agent will read it" assumption goes
unverified. This project fixes that with a **slim, human-first issue body** plus an attached
**`llm.txt` artifact** that carries the exhaustive machine detail — and a validator that keeps
the two honest.

This folder is the **reference implementation**: a runnable skill, a validator, a red/green
demo, and the strategy + RFC that turn it into an org-wide convention.

## Start here
| Read this | For |
|---|---|
| [`RESEARCH-AND-RECOMMENDATION.md`](./RESEARCH-AND-RECOMMENDATION.md) | The full research + the locked strategy (section 0 answers "skill vs feature vs talk to teams"). |
| [`RFC.md`](./RFC.md) | The one-page proposal to hand the artifacts team + peer teams. Dogfoods the format. |
| [`SKILL.md`](./SKILL.md) | The `humanize-issue` skill itself — the recipe an agent follows. |
| [`demo/`](./demo/) | The before/after proof (RED without the skill, GREEN with it). |

## The convention in one screen
**Human body, fixed order:** TL;DR → What happened → Root cause (cite `source:line` + a measured
number) → Why it recurs / why now → What we're asking for (one problem per issue) → What we are
NOT claiming → Chesterton's Fence → Artifact.

**`llm.txt` sidecar:** 13 required keys (issue_kind, title, one_line, status, severity,
owning_area, proven[], not_claimed[], mechanism[], related_issues[], incident_ref,
credible_record, data_handling) with enums for issue_kind/status/severity. Machine detail lives
here, not in the body.

**Dual-ship + reader check:** the sidecar ships twice — attached as an artifact **and** embedded
in a collapsed `<details>` block in the body (guaranteed fallback for agents that can't open the
attachment). A `read_token` line lets a human ask "what was the read_token?" and instantly catch
an agent that only skimmed.

## Proof it works (test-driven)
Built RED→GREEN, the writing-skills way: prove the failure first, then prove the skill fixes it.

| | RED (no skill) | GREEN (with skill) |
|---|---|---|
| Tenant/PII leak | leaked a customer name + a bare `business_id` | **zero** — records what it withheld |
| Body shape | ~700 words, no TL;DR, 7-step acceptance wall | **~330 words**, TL;DR first, 8 sections |
| Honesty | over-claimed an inferred mechanism as proven | explicit `not_claimed` section |
| Artifact | none | full schema, dual-shipped, `read_token` |
| Validator | fails on all checks | **exits clean** |

Raw evidence: [`demo/red-baseline.md`](./demo/red-baseline.md) (+ `red-baseline-raw.md`) and
[`demo/green.md`](./demo/green.md) (+ `green.llm.txt`).

## Run the validator
```bash
# schema + enum + cross-field + dual-ship consistency (body <details> vs standalone)
python3 validate-llmtxt.py demo/green.llm.txt

# leak-scan any file (issue body, PR text) for tenant names + bare ids
python3 validate-llmtxt.py --scan demo/green.md

# self-test: validates the gold fixtures + a crafted-bad sidecar
python3 validate-llmtxt.py --self-test
```
Exit `0` = clean, `1` = problems found, `2` = usage error. Tenant names to block live in
[`tenant-denylist.txt`](./tenant-denylist.txt) (team-editable, `#` for comments).

**Why a validator and not just prose in the skill:** it already caught real drift in
hand-written fixtures — the embedded and standalone copies of `credible_record` disagreed.
Careful authors still drift; mechanical enforcement is the point.

## The rollout (sequenced, not either/or)
1. **Now — skill + validator (this folder).** Two-way door: ships this week, in our control,
   works today via the embedded `<details>` fallback even without the staff-only artifacts
   feature.
2. **Next — productize with the artifacts team.** Hand them [`RFC.md`](./RFC.md) and this
   reference impl: native `llm.txt` artifact type, schema validation at attach time, a
   reader-verification surface, and enablement so every Copilot knows artifacts exist.
3. **Alongside — pilot with 2-3 peer teams.** Two weeks on real issues, report friction. Turns
   enthusiasm into adoption data.

Full reasoning (two-way vs one-way doors, leverage, alternatives rejected) is in
[`RESEARCH-AND-RECOMMENDATION.md` §0](./RESEARCH-AND-RECOMMENDATION.md).

## File map
```
RESEARCH-AND-RECOMMENDATION.md   research + locked strategy (§0 = the decision)
RFC.md                           one-page proposal (dogfoods the format)
SKILL.md                         the humanize-issue skill
validate-llmtxt.py               schema + leak + dual-ship validator (self-testing)
tenant-denylist.txt              blocked tenant names (team-editable)
epic-draft.md / .llm.txt         a ready-to-file Epic that dogfoods the format
demo/red-baseline.md             "before": 7 failures a cold agent makes
demo/red-baseline-raw.md         verbatim cold-agent output (leak-scan target)
demo/green.md / green.llm.txt    "after": same task with the skill, validates clean
```
