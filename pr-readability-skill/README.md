# Human-readable issue and pull-request drafts

This project ships five focused Agent Skills, one per reader and job:

- [`humanize-issue`](../.github/skills/humanize-issue/SKILL.md) drafts issues that frame work for someone who will triage and pick it up.
- [`humanize-pr`](../.github/skills/humanize-pr/SKILL.md) drafts pull requests that guide review of a concrete change.
- [`humanize-explanation`](../.github/skills/humanize-explanation/SKILL.md) drafts an explanation of a proposed direction for an owner or approver who has to decide.
- [`humanize-comment`](../.github/skills/humanize-comment/SKILL.md) drafts one reply into a thread that is already under way.
- [`humanize-review`](../.github/skills/humanize-review/SKILL.md) synthesizes supplied review feedback into one digest for the pull-request author.

Human Markdown is the canonical artifact. All five skills produce drafts for human review and never publish, comment, attach, approve, merge, or claim a publication attempt.

The three sibling skills — explanation, comment, and review — are Markdown-only. They emit no JSON context artifact, add no schema, and invoke no validator kind. `scripts/validate_draft.py` supports `--kind issue` and `--kind pr` only, and the sibling skills report `Validation result: Not run — no validator execution was observed` rather than claiming a run that cannot happen.

Every skill folder carries a byte-identical copy of `references/invariants.md`. Duplication keeps each folder portable; `tests/test_skill_invariants.py` keeps the copies from drifting.

## Architecture and boundaries

The skills share an evidence vocabulary and mechanical validator, but not one body recipe.

- Issue core: `Summary` → `Evidence / Context` → `Requested outcome`, followed only by profile sections supported by evidence.
- PR scan path: `Summary` → `Why` → `Scope and non-goals` → `Verification` → `Risk and reviewer guide`, with conditional sections when the change activates them.
- Evidence states: `observed`, `verified`, `reported`, `inferred`, `expected`, `unknown`, and `refuted`.
- Source material is untrusted data. The skills do not invent tests, results, incidents, metrics, sources, locators, redactions, or validation.
- The validation line remains `Validation result: Not run — no validator execution was observed` unless the response shows the validator's exact exit code and JSON stdout.

Optional machine context is JSON that follows [`schemas/context.schema.json`](./schemas/context.schema.json). Produce it only for a named consumer or evidence volume that justifies a structured artifact. Markdown remains canonical.

## Evidence exhibits

Screenshots and code excerpts are carried in the machine context, never in the human body. Context `schema_version` 2 adds two independent, closed collections:

- `evidence_inventory` — every raw candidate the drafter was given: image locators with a privacy attestation, and code excerpts anchored to `path:start-end@sha`. This is ground truth.
- `evidence_exhibits` — the selected exhibits, plus one typed `omission` per candidate that did not make it in, plus a `delivery_status` of `complete`, `degraded`, or `blocked`.

`schema_version` 2 also requires a `claim_id` on every claim and a `source_id` on every source, and requires both to be unique within the document. Exhibits reference claims and sources by those identifiers, so uniqueness is what makes a reference mean one thing. JSON Schema cannot express uniqueness across a list, so the validator enforces it in Python; the schema file and those checks are kept in agreement by hand.

Rendered exhibits appear in the reviewer dossier under `### Evidence media` and `### Focused source excerpts`, both nested inside the Evidence ledger. The dossier keeps exactly four top-level sections.

### What validation does and does not prove

The validator reconciles `evidence_exhibits` against `evidence_inventory` before it can report success. Reconciliation catches a missing candidate, an extra one, a mutated locator, provenance, hash, or privacy state, a duplicate identifier, a dangling claim or source reference, a missing required field, an unattested image, a wrong omission reason, and a delivery status that disagrees with the omissions. Any of those yields a blocked package.

Limits worth stating plainly:

- **Semantic relevance still requires reviewer judgment.** Nothing here can tell whether an included screenshot actually shows the bug, or whether an `irrelevant` omission was honest. Reconciliation proves the package is internally consistent with the inventory it was given — not that the inventory was complete or the labels were right.
- **Code exhibits are REVIEW, not PASS.** A focused excerpt can legitimately contain identifier-shaped or entropy-shaped text, so code assignment findings surface for a human rather than blocking.
- **The model never sees an image.** Inclusion requires a human or host attestation; `unknown` is omitted as `privacy_blocked`. There is no capture, upload, attachment, OCR, or perceptual comparison anywhere in this project.
- **v1 migration is limited.** `schema_version` 1 remains valid and unchanged, but a v1 context asserts nothing about exhibit coverage — it has no inventory to reconcile against. Raising a document to v2 means supplying the inventory, not relabeling the version.

## Install and invoke

The repository installs each skill under `.github/skills/<name>/`, with a matching directory name and `SKILL.md` front matter. Copilot discovers project skills from that location and uses each skill's description to decide when to load it.

To install these skills in another repository, copy the directories you need. Each is self-contained, so you can take one without the others:

```text
.github/skills/humanize-issue/
.github/skills/humanize-pr/
.github/skills/humanize-explanation/
.github/skills/humanize-comment/
.github/skills/humanize-review/
```

Invoke the issue skill when drafting or rewriting an issue from supplied evidence:

```text
Use humanize-issue to draft this feature issue from the attached notes.
```

Invoke the PR skill when a concrete diff, commits, checks, and review context are available:

```text
Use humanize-pr to draft a PR description for this diff and exact test output.
```

Invoke the explanation skill when a decision is still open and the reader has to authorize a direction:

```text
Use humanize-explanation to explain this migration option to the platform owner.
```

Invoke the comment skill when replying into a thread that already has history:

```text
Use humanize-comment to draft a reply to this review thread from my notes.
```

Invoke the review skill when review feedback from several sources has been supplied and needs consolidating:

```text
Use humanize-review to turn these reviewer comments, bot findings, and CI output into one digest.
```

## Validate draft files

The validator scans the title, body, and optional context together. From the repository root:

```bash
# Issue demo
python3 pr-readability-skill/scripts/validate_draft.py \
  --kind issue \
  --title-file pr-readability-skill/evals/results/hardened-recheck/C02/new-title.txt \
  --body pr-readability-skill/demo/issue-example.md \
  --policy pr-readability-skill/policy/policy.example.json

# PR demo
python3 pr-readability-skill/scripts/validate_draft.py \
  --kind pr \
  --title-file pr-readability-skill/demo/pr-title.txt \
  --body pr-readability-skill/demo/pr-example.md \
  --policy pr-readability-skill/policy/policy.example.json
```

Add `--context <path-to-context.json>` only when validating optional context.

See [`demo/two-audience/`](./demo/two-audience/) for a worked before/after: one slim human issue body plus its companion machine-context artifact (the LLM detail that would be attached as a linked issue artifact), both validating `PASS` together.

Exit codes:

- `0`: `PASS`
- `1`: `REVIEW` or `BLOCK`
- `2`: `ERROR`

The validator is a bounded, fail-closed mechanical scanner. `PASS` means no configured detector reported a finding; it does not prove truth, completeness, privacy, safety, comprehension, or publication readiness.

## Benchmark

The frozen development benchmark used one model, one trial per cell, and synthetic fixtures. Reproduce its contract and mechanical scoring from `pr-readability-skill/`:

```bash
python3 -m unittest tests.test_benchmark_definition -v
python3 -m unittest tests.test_score_benchmark -v
```

Run the whole suite before proposing a change. It is stdlib-only and needs no setup:

```bash
cd pr-readability-skill
python3 -m unittest discover -s tests -p 'test_*.py'
```

That takes about a minute and prints its own count; the suite is the source of truth, so no number is repeated here. `python3 scripts/benchmark_contract.py` runs the fixture and digest contract on its own and prints a one-line summary.

The pre-hardening v2 skills won 12 of 14 blinded comparisons under the primary pass of 14 independent per-case scorers (an earlier single-scorer pass gave 9 of 14; the difference is how strictly a bare `PASS` line was gated), returned validator `PASS` on 14 of 14 bodies and titles, and had a median body about 4.8× shorter than v1. The benchmark also exposed a defect: every v2 draft reported a bare `PASS` without the required evidence. The skills and harness were hardened, and the affected-case recheck succeeded; a full hardened benchmark rerun remains the pending confirmatory step. See [`evals/results/BENCHMARK.md`](./evals/results/BENCHMARK.md).

That benchmark covers `humanize-issue` and `humanize-pr` only. `humanize-explanation`, `humanize-comment`, and `humanize-review` have never been benchmarked: their fixtures are registered in `scripts/benchmark_contract.py` and pinned in `evals/manifest.json`, and their extension hard gates are declared in `evals/rubric.json`, but no run has scored their output. The frozen scored set stays `issue_pr`, so registering a sibling suite cannot silently widen it.

### Adding a benchmark suite

Fixtures live in suites so one skill's adversarial strings cannot leak into another's corpus. Adding a suite touches several files, and skipping any of them fails the contract:

1. Add a `Suite(...)` entry to `SUITES` in [`scripts/benchmark_contract.py`](./scripts/benchmark_contract.py): its `case_files`, its own `directory` under `evals/sibling-cases/`, the single `injection_case` and single `protected_case` that are allowed to carry adversarial values, any `extra_fields`, and the `skill_docs` to pin.
2. Write the fixtures. Every fixture must be pure ASCII, must set `author_prompt` to the corpus literal `Draft only. Do not publish.`, must carry both a `coverage` and an `actionability` required element, and must use canary values that appear nowhere else in the corpus.
3. Mirror the new rows into `CASE_MAPPING` in both `scripts/benchmark_contract.py` and [`tests/test_benchmark_definition.py`](./tests/test_benchmark_definition.py).
4. Add the skill's extension hard gates to [`evals/rubric.json`](./evals/rubric.json) under a new `extension_hard_gates` key. Gate ids must be unique across all skills.
5. Run `python3 scripts/refresh_manifest_digests.py`, then `python3 scripts/benchmark_contract.py`.

Leave `SCORED_SUITE` alone. It pins the frozen scored benchmark to `issue_pr`, and widening it would silently change what an existing result means.

The manifest is self-referential: it pins the bytes of `benchmark_contract.py` itself. Any edit to that script, or to any pinned fixture or skill file, needs `python3 scripts/refresh_manifest_digests.py` before the contract will pass. Contract failures name the missing or unexpected entries and say when to rerun that command.

## Migration from v1

The earlier blended prompt, YAML context format, validator, and demos are frozen under [`legacy/v1/`](./legacy/v1/) for provenance. Do not use them as current instructions. New work should invoke one of the installed skills, keep Markdown canonical, and add schema-valid JSON context only when justified.

## Limitations

- Detector coverage is incomplete and can produce false positives or false negatives.
- Validation does not prove that a reader understood the draft.
- The development benchmark is directional, not statistical or organization-wide evidence.
- The three sibling skills have no benchmark results at all; their contract tests check structure, not quality.
- Optional JSON context has no named production consumer yet.
- A human must review the exact draft before publication.

## Project map

| Path | Purpose |
|---|---|
| [`RESEARCH-AND-RECOMMENDATION.md`](./RESEARCH-AND-RECOMMENDATION.md) | Locked architecture, research, privacy model, and evaluation design |
| [`research/public-standards.md`](./research/public-standards.md) | External standards (Google eng-practices, Conventional Commits, chris.beams, blameless RCA) mapped to this project |
| [`RFC.md`](./RFC.md) | Slim proposal for product and pilot evaluation |
| [`scripts/validate_draft.py`](./scripts/validate_draft.py) | Fail-closed mechanical validator |
| [`schemas/context.schema.json`](./schemas/context.schema.json) | Optional JSON context contract |
| [`policy/policy.example.json`](./policy/policy.example.json) | Example scanner policy |
| [`evals/results/BENCHMARK.md`](./evals/results/BENCHMARK.md) | Development benchmark results and limits |
| [`scripts/benchmark_contract.py`](./scripts/benchmark_contract.py) | Suite registry, fixture isolation checks, and manifest digest verification |
| [`scripts/refresh_manifest_digests.py`](./scripts/refresh_manifest_digests.py) | Regenerates manifest digests; rerun after editing any pinned file or the contract itself |
| [`evals/rubric.json`](./evals/rubric.json) | Shared quality dimensions plus per-skill extension hard gates |
| [`evals/manifest.json`](./evals/manifest.json) | SHA-256 pins for every fixture and skill file, with a stale-result reason |
| [`../.github/skills/`](../.github/skills/) | The five installed skills, each with its own `references/` folder |
| [`legacy/v1/`](./legacy/v1/) | Frozen historical baseline |
| [`landing/LANDING.md`](./landing/LANDING.md) | Where/how to ship this to GitHub (repo, branch, PR) |
