# RFC: Evaluate human-readable issue and pull-request drafts

**Status:** Draft for review  
**Audience:** Copilot, artifacts, and pilot teams

## Summary

This project ships two Agent Skills: `humanize-issue` for work-framing drafts and `humanize-pr` for change-review drafts. Both keep human Markdown canonical, mark evidence states, treat source material as untrusted, and stop at a draft for human review.

This RFC asks the Copilot and artifacts teams to evaluate a named machine-consumer need before standardizing any structured context format. It also asks pilot teams to test whether the skills improve real review workflows.

## Established facts

Local artifacts establish that:

- the two skills are installed under `.github/skills/<name>/` and use distinct issue and PR body shapes;
- optional machine context is JSON governed by `schemas/context.schema.json`;
- `scripts/validate_draft.py` scans generated text surfaces together, fails closed on configured errors, and returns bounded mechanical findings;
- the pre-hardening development benchmark favored v2 in 12 of 14 blinded comparisons (primary pass of 14 independent per-case scorers; an earlier single-scorer pass gave 9 of 14), produced validator `PASS` on 14 of 14 bodies and titles, and reduced median body length by about 4.8×;
- that benchmark also found an unsupported bare-`PASS` claim; the skills were hardened and the affected cases were rechecked, while the full confirmatory rerun remains pending.

The benchmark is directional: one model, one trial per cell, and synthetic fixtures. Validator `PASS` does not establish truth, completeness, privacy, safety, or reader comprehension.

## Product hypotheses

The following claims need pilot evidence:

- A shorter, evidence-grounded issue or PR body helps humans find the request or review decision faster.
- Separate issue and PR skills reduce profile bleed compared with one blended recipe.
- Some machine workflow may need structured context beyond canonical Markdown.

The current artifacts do not identify a production consumer for optional JSON context and do not establish organization-wide productivity gains.

## Requested evaluation

### Copilot and artifacts teams

Identify a named component or workflow that cannot reliably consume the canonical Markdown. For that consumer, document:

- the decision it must make;
- the fields it needs;
- how it retrieves and validates the context;
- its privacy, retention, and versioning constraints.

If no such consumer exists, do not standardize a context format. If one exists, evaluate the existing JSON schema as an experiment, then revise it from observed consumer needs.

### Pilot teams

Use the skills on sanitized internal drafts, keep publication manual, and record author edits, missing-information requests, trigger mistakes, validator findings, and reviewer feedback. Rerun the full benchmark with the hardened skills before treating the development headline as final.

## Org-wide distribution (the mechanism, and the gap)

Org-wide reach is the goal, but Copilot skills do **not** propagate the way issue/PR
templates do. Verified mechanics:

- Skills are discovered **per repository** from that repo's `.github/skills/`. There
  is **no** automatic inheritance of `.github/skills/` from an org-level `.github`
  repo. [S1][S2]
- What *does* propagate org-wide from the org `.github` repo: community health files
  and **`.github/copilot-instructions.md`**, which applies as a default to repos that
  lack their own. [S3]
- Personal skills in `~/.copilot/skills/` apply to one developer across all repos —
  how this convention is used informally today, but not org governance.

Recommended rollout, lowest-risk first:

1. **Pilot** in `github/enterprise-primitives` (per-repo `.github/skills/`) to prove value.
2. **Canonical skills repo + sync automation:** one source-of-truth repo owns the two
   skills; a GitHub Action, template repo, or script copies them into each
   participating repo's `.github/skills/`, versioned and reviewed — matching this
   project's manifest/CI discipline.
3. **Org `.github/copilot-instructions.md` pointer:** add a short org-wide instruction
   summarizing the convention and linking the canonical repo. This propagates
   automatically but is guidance, not a discovered skill, so it complements rather
   than replaces the sync.
4. **Product ask to Copilot:** first-class org/enterprise distribution of skills
   (today it requires sync glue) — the concrete platform gap this RFC surfaces.

[S1] GitHub Docs — Adding agent skills for GitHub Copilot: <https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills>
[S2] Microsoft Learn — Use Agent Skills with GitHub Copilot: <https://learn.microsoft.com/en-us/visualstudio/ide/copilot-agent-skills>
[S3] GitHub Docs — Creating a default community health file (org `.github` repo defaults, incl. `copilot-instructions.md`): <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file>

## Boundaries

- The skills draft only; publication and privileged actions remain outside their authority.
- Structured context is optional and never replaces the human Markdown.
- Conditional sections appear only when supplied evidence supports them.
- The validator reports configured mechanical checks and cannot certify the draft.
- Human review of the exact publication candidate remains required.

## References

- [`RESEARCH-AND-RECOMMENDATION.md`](./RESEARCH-AND-RECOMMENDATION.md)
- [`evals/results/BENCHMARK.md`](./evals/results/BENCHMARK.md)
- [`schemas/context.schema.json`](./schemas/context.schema.json)

Evidence gaps / assumptions: Pilot results and a named production machine consumer have not been supplied.

Validation result: Not run — no validator execution was observed

Action taken: None — draft only.
