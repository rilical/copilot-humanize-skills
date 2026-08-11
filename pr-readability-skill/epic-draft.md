Title: Pilot evidence-grounded issue and pull-request drafts

## Summary

Pilot the shipped `humanize-issue` and `humanize-pr` skills as separate, draft-only workflows. Keep issue and pull-request bodies concise for human review, preserve uncertainty, and evaluate structured machine context only after identifying a consumer that needs it.

## Evidence / Context

The project now contains two discoverable skills, a fail-closed mechanical validator, an optional JSON context schema, and a frozen v1 baseline.

The pre-hardening development benchmark favored v2 in 12 of 14 blinded comparisons (primary pass of 14 independent per-case scorers; an earlier single-scorer pass gave 9 of 14), returned validator `PASS` on all 14 bodies and titles, and produced a median body about 4.8× shorter than v1. The same run exposed unsupported bare-`PASS` claims. The skills were hardened and the affected cases were rechecked; the full confirmatory rerun is still pending.

This evidence is directional, not statistical. Validator `PASS` does not prove truth, completeness, privacy, safety, or comprehension.

## Requested outcome

- Pilot both skills on sanitized internal drafts with human publication review.
- Record author edits, missing evidence, trigger mistakes, validator findings, and reviewer feedback.
- Run the full confirmatory benchmark against the hardened skills.
- Ask the Copilot and artifacts teams to identify a named machine consumer before standardizing optional context.
- Decide the next rollout step from pilot and confirmatory evidence.

## Scope

This Epic covers draft generation, mechanical validation, benchmark confirmation, and pilot learning. It does not add automatic publication, promise that a reader consumed the context, or make structured context a requirement.

## Workstreams / child issues

- Skill pilot and feedback collection.
- Hardened benchmark rerun.
- Named-consumer evaluation with the Copilot and artifacts teams.
- Documentation updates based on observed results.

## Supporting artifacts

- [`README.md`](./README.md) — current architecture and usage.
- [`RESEARCH-AND-RECOMMENDATION.md`](./RESEARCH-AND-RECOMMENDATION.md) — research, decisions, and privacy model.
- [`evals/results/BENCHMARK.md`](./evals/results/BENCHMARK.md) — benchmark method, results, defect, and limits.
- [`schemas/context.schema.json`](./schemas/context.schema.json) — optional JSON context contract.
- [`legacy/v1/`](./legacy/v1/) — frozen historical baseline.

Evidence gaps / assumptions: No pilot results or named production machine consumer were supplied.

Validation result: Not run — no validator execution was observed

Action taken: None — draft only.
