# copilot-humanize-skills

Two GitHub Copilot Agent Skills for concise, evidence-grounded issue and PR drafts:

- `.github/skills/humanize-issue/` — work-framing issue drafts
- `.github/skills/humanize-pr/` — change-review PR drafts

Supporting reference project (validator, fixed benchmark, docs) lives in
[`pr-readability-skill/`](./pr-readability-skill/). Start at
[`pr-readability-skill/README.md`](./pr-readability-skill/README.md).

Human Markdown is canonical; optional machine context is JSON attached as a linked
issue/PR artifact. Skills are draft-only and never publish.
