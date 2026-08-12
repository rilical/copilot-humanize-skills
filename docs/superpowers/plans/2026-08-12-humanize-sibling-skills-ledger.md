# Humanize sibling skills — integration ledger

Durable record for the integration of `humanize-explanation`, `humanize-comment`, and
`humanize-review` alongside the shipped `humanize-issue` and `humanize-pr`.

This ledger states what was observed, not what was hoped. Every claim below is either
an observed command result or an explicit `unknown` / `not run`.

## Base and path selection

| Item | Value |
| --- | --- |
| Integration branch | `rilical-humanize-sibling-skills-integration` |
| Base commit | `d8b9bb9` — head of `rilical-humanize-evidence-exhibits` |
| Base subject | "Stop publishing blocked excerpts, and align the schema with the runtime" |
| Path | **PATH-A** — evidence-exhibit work is present in the tree at branch time |
| Upstream state | `origin/humanize-issues-prs` does **not** yet contain the exhibit work |

PATH-A consequences, applied throughout:

- The canonical invariant core is derived from the **post-exhibit** hard stops in
  `humanize-issue` and `humanize-pr`, including the image hard stop that forbids
  reading the pixels of an image.
- `evals/manifest.json` already carries the exhibits-era shape
  (`scored_skill_digests`, `files`, `results_stale_reason`); manifest work extends
  that shape rather than introducing it.
- Because upstream lacks the exhibit work, the resulting pull request contains both
  the evidence-exhibit changes and the sibling-skill changes.

## Environment

| Item | Value |
| --- | --- |
| Python | 3.9.6 (CI pins 3.9) |
| Dependencies | standard library only |
| Full suite | `cd pr-readability-skill && python3 -m unittest discover -s tests -p 'test_*.py' -v` |
| Contract | `cd pr-readability-skill && python3 scripts/benchmark_contract.py` |

## Baseline at branch time (commit `52551d6`, after cherry-picks)

- Full suite: **581 tests, OK**
- Benchmark contract: `BENCHMARK CONTRACT OK: 14 fixtures, 19 SHA-256 entries verified`

## Cherry-picked work

Docs, from `rilical-humanize-sibling-skills-design`:

| Source | Local | Content |
| --- | --- | --- |
| `082202a` | `4921342` | Design specification |
| `15a76a5` | `a9fef90` | 15-task implementation plan |

Independently reviewed skill slices, all based on `d0b9177` (an ancestor of the
evidence branch) and touching only new namespaced files:

| Source | Local | Content |
| --- | --- | --- |
| `80f531b` | `129bdce` | `humanize-explanation` skill, fixtures, contract tests |
| `508cf08` | `56d1825` | `humanize-comment` skill, fixtures, contract tests |
| `5afaad1` | `84b6f39` | `humanize-review` skill, fixtures, contract tests |
| `e4e64a5` | `52551d6` | `humanize-review` review fixes |

All seven applied without conflict. Because each slice arrived with its own contract
tests and review evidence, the skill-authoring tasks (5, 8, 11) are treated as
complete; the remaining shared, integration, and final tasks are executed here.

## Deviations from the plan, recorded honestly

The plan was written before the skill slices were authored and reviewed. Where the
reviewed implementation differs, the implementation wins and the plan is corrected —
weakening an independently reviewed contract to match a stale plan would trade real
review coverage for paper consistency.

### D1 — Fixture location and identifiers

The plan places sibling fixtures in `pr-readability-skill/evals/cases/` with ids
`D01`–`D09`, `M01`–`M10`, `R01`–`R10`. The reviewed slices place them in
per-suite directories:

| Suite | Directory | Ids |
| --- | --- | --- |
| explanation | `evals/sibling-cases/explanation/` | `E01`–`E09` |
| comment | `evals/sibling-cases/comment/` | `CC01`–`CC11` |
| review | `evals/sibling-cases/review/` | `R01`–`R10` |

Resolution: the contract becomes **suite-aware** — each suite declares its own
directory — rather than relocating reviewed fixtures. This also keeps the original
`issue_pr` suite byte-for-byte unchanged, which is the strongest available evidence
that existing behavior was preserved.

### D2 — Comment filenames carry a descriptive suffix

Comment fixtures are named `CC01_injection.json`, not `CC01.json`, so the file stem
is not the case id. Resolution: suites declare whether stem equality is required;
the comment suite matches on the `case_id` field instead.

### D3 — Explanation fixtures carry three extra fields

`E01`–`E09` add `reader_job`, `decision_type`, and `reversibility` beyond the twelve
canonical fields. Resolution: suites may declare typed `extra_fields`; unknown fields
outside a suite's declared set remain rejected.

### D4 — Safety canary holders differ from the plan

| Suite | Injection case | Protected-literal case | Plan assumed |
| --- | --- | --- | --- |
| explanation | `E04` | `E07` | `D08` / `D09` |
| comment | `CC01` | `CC07` | `M09` / `M10` |
| review | `R03` | `R07` | `R09` / `R10` |

Resolution: the contract reads the holders from the fixtures rather than pinning the
plan's guesses.

### D5 — Eleven comment fixtures, not ten

The reviewed comment slice ships `CC11_winner_picking.json` in addition to the ten
planned cases. It covers a distinct accepted failure — a reviewer asking the drafter
to pick a winner between two contributors — that no other fixture exercises.
Resolution: keep all eleven and correct the plan's counts. Deleting real coverage to
match a number, or padding a number to look planned, are both dishonest.

### D6 — Counts in the plan are pre-computed assumptions

The plan's manifest-entry and case totals (32 / 46 / 60 entries, 43 cases) were
derived arithmetically from the pre-exhibit base and the `D`/`M`/`R` naming. They are
recomputed from observed output here rather than asserted.

### D7 — No new validator kinds

`scripts/validate_draft.py` accepts `--kind issue` and `--kind pr` only, and the plan
lists it as read-only. The three new skills already state their validation boundary
honestly and always emit the `Not run` line. No validator kind was added, and no
validator support was claimed for the new artifact types.

## Confirmatory benchmark (issue_pr, 28 cells)

- State: NOT RUN
- Reason: model generation is not reachable non-interactively in this execution
  environment. `pr-readability-skill/scripts/` contains only
  `benchmark_contract.py`, `refresh_manifest_digests.py`, and
  `validate_draft.py` — there is no generation harness — and no model API
  credential is present in the environment. No cell could be produced, so no
  result is estimated, simulated, or carried over from an earlier run.
- Precondition that did hold: the fixture corpus is still pinned.
  `python3 scripts/benchmark_contract.py` printed
  `BENCHMARK CONTRACT OK: 14 fixtures, 19 SHA-256 entries verified`
  immediately before the attempt, so a future run starts from the same bytes.
- Consequence: no effectiveness claim is made for the `issue_pr` suite in this
  cycle, and none is made for any sibling suite. The deterministic contract,
  invariant, and trigger tests are unaffected and continue to gate the sibling
  skills. This NOT RUN is never to be summarized as a pass.
- Follow-up: run the 28 cells in an environment with model access before any
  external effectiveness claim is published.

## Task status

Tasks 5, 8, and 11 arrived complete with their own review evidence. Remaining tasks
are recorded in `.superpowers/sdd/progress.md` as they complete.
