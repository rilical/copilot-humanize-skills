## Summary

Add two Copilot skills — `humanize-issue` and `humanize-pr` — under `.github/skills/`, plus a reference project (`pr-readability-skill/`) with a fail-closed validator, a fixed 14-case benchmark, and docs. The skills draft concise, evidence-grounded issue/PR bodies and keep exhaustive machine detail in optional context intended for attachment as a linked issue artifact.

## Why

Agents author most of our issues and PRs and optimize for other agents, so bodies bloat and humans stop reading. This formalizes the concise-body-plus-optional-context convention discussed for Epic #5951 into installable skills the whole team can use today.

## Scope and non-goals

Adds the two skills, the validator, the benchmark, demos, RFC, and epic draft. It does not modify existing code, does not standardize a mandatory machine-readable sidecar, and does not depend on the staff-only artifacts feature to function.

## Verification

- `python3 -m unittest discover -s tests` — `Ran 78 tests` and `OK`
- `python3 scripts/validate_draft.py --kind issue ...` on the shipped demo — `PASS` (exit 0)
- `python3 scripts/validate_draft.py --kind pr ...` on the shipped demo — `PASS` (exit 0)

## Risk and reviewer guide

Low: additive skills and tooling with no change to application code. Start with `pr-readability-skill/README.md` for the architecture, then the two `SKILL.md` files, then `evals/results/BENCHMARK.md` for the development benchmark and its honest limitations (one model, one trial per cell, synthetic fixtures; a bare-PASS defect was found and hardened out, and a full confirmatory re-run is the pending follow-up).
