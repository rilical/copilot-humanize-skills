# copilot-humanize-skills

Five GitHub Copilot Agent Skills for concise, evidence-grounded drafts. Each one
is written for a different reader with a different next move.

## Skills

| Skill | Reader | Job |
| --- | --- | --- |
| `humanize-issue` | Someone triaging or picking up work | Open or rewrite a tracked issue |
| `humanize-pr` | A reviewer about to read a diff | Describe what the diff does and why |
| `humanize-explanation` | An owner or approver | Explain a direction so they can decide |
| `humanize-comment` | Warm thread participants | Reply into an existing discussion |
| `humanize-review` | A pull-request author | Relay supplied review feedback |

Each skill installs from `.github/skills/<name>/` and carries its own
`references/` folder, so a folder can be copied into another repository on its
own.

All five share one invariant core in `references/invariants.md`, duplicated
per folder so each skill stays portable, and kept byte-identical by
`pr-readability-skill/tests/test_skill_invariants.py`. The invariant core is
what every skill must obey regardless of reader: draft-only, no invented
evidence, one fixed set of evidence states, and the exact validation and action
lines. Each skill then adds its own hard stops on top.

Supporting reference project (validator, fixed benchmark, docs) lives in
[`pr-readability-skill/`](./pr-readability-skill/). Start at
[`pr-readability-skill/README.md`](./pr-readability-skill/README.md).

## What is and is not benchmarked

`humanize-issue` and `humanize-pr` have a frozen development benchmark, and its
stored results are stale relative to the current skill text; see
[`pr-readability-skill/evals/results/BENCHMARK.md`](./pr-readability-skill/evals/results/BENCHMARK.md).

`humanize-explanation`, `humanize-comment`, and `humanize-review` have
never been benchmarked. Their fixtures and skill files are pinned by SHA-256 in
`pr-readability-skill/evals/manifest.json`, and their extension hard gates are
defined in `evals/rubric.json`, but no stored result describes their output
quality. Fixtures and gates are a written contract, not evidence of behaviour.

Nothing here is organization-wide evidence of effectiveness.

## Artifacts

Human Markdown is canonical; optional machine context is JSON attached as a linked
issue/PR artifact. Skills are draft-only and never publish.

Context schema v2 adds two independent collections: `evidence_inventory` holds every
raw screenshot and code-excerpt candidate, and `evidence_exhibits` holds the selected
exhibits plus a typed reason for each omission. The validator reconciles one against
the other, so a silently dropped candidate blocks the package.

Schema v2 and the JSON context artifact belong to `humanize-issue` and
`humanize-pr`. The three sibling skills are Markdown-only: they emit no
artifact, change no schema, and invoke no validator kind that does not exist.
They still carry the evidence-exhibit rule in prose — a relevant supplied
screenshot or code excerpt is either included or omitted with a typed reason,
never silently lost, and never captured, uploaded, or attached by the skill.
