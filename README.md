# copilot-humanize-skills

Two GitHub Copilot Agent Skills for concise, evidence-grounded issue and PR drafts:

- `.github/skills/humanize-issue/` — work-framing issue drafts
- `.github/skills/humanize-pr/` — change-review PR drafts

Supporting reference project (validator, fixed benchmark, docs) lives in
[`pr-readability-skill/`](./pr-readability-skill/). Start at
[`pr-readability-skill/README.md`](./pr-readability-skill/README.md).

Human Markdown is canonical; optional machine context is JSON attached as a linked
issue/PR artifact. Skills are draft-only and never publish.

Context schema v2 adds two independent collections: `evidence_inventory` holds every
raw screenshot and code-excerpt candidate, and `evidence_exhibits` holds the selected
exhibits plus a typed reason for each omission. The validator reconciles one against
the other, so a silently dropped candidate blocks the package.
