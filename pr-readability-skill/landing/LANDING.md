# Landing plan — where this ships and how

**Status:** ready to land. This workspace is a **folder session (no git)**, so nothing
is on a branch yet. This file is the turnkey plan to put it on GitHub.

## Decision

| Question | Answer |
|---|---|
| Repo | **`github/enterprise-primitives`** (home of Epic #5951; already a configured project) |
| Branch | `humanize-issues-prs` (off `main`; the app prepends the configured username prefix automatically) |
| PR | **Draft**, linking Epic #5951; description dogfooded with `humanize-pr` (see `landing/pr-body.md`, validates PASS) |
| Later | Org-wide: skills don't auto-propagate from an org `.github` repo — stand up a canonical skills repo + sync automation (Action/template) into each repo's `.github/skills/`, optionally with an org `.github/copilot-instructions.md` pointer. See `RFC.md` → "Org-wide distribution" |

## File mapping (source → repo)

| From this workspace | To in `enterprise-primitives` |
|---|---|
| `.github/skills/humanize-issue/` | `.github/skills/humanize-issue/` |
| `.github/skills/humanize-pr/` | `.github/skills/humanize-pr/` |
| `pr-readability-skill/` | `pr-readability-skill/` (top-level) |

The two skills MUST land under `.github/skills/` so Copilot auto-discovers them for
everyone on the repo. The reference project rides alongside for the validator, evals,
RFC, and docs.

## Commands (run from an isolated worktree on `enterprise-primitives`)

```bash
# 1. New branch off main
git switch -c humanize-issues-prs origin/main

# 2. Copy the deliverable in (SRC = this folder workspace)
SRC="/Users/omarghabayen/Downloads/Enterprise Platform Safeguard "
mkdir -p .github/skills
cp -R "$SRC/.github/skills/humanize-issue" .github/skills/
cp -R "$SRC/.github/skills/humanize-pr"    .github/skills/
cp -R "$SRC/pr-readability-skill"          ./pr-readability-skill

# 3. Prove it lands green in the new repo
( cd pr-readability-skill && python3 -m unittest discover -s tests )
python3 pr-readability-skill/scripts/validate_draft.py --kind issue \
  --title-file pr-readability-skill/demo/issue-title.txt \
  --body pr-readability-skill/demo/issue-example.md \
  --policy pr-readability-skill/policy/policy.example.json
python3 pr-readability-skill/scripts/validate_draft.py --kind pr \
  --title-file pr-readability-skill/demo/pr-title.txt \
  --body pr-readability-skill/demo/pr-example.md \
  --policy pr-readability-skill/policy/policy.example.json

# 4. Commit + open a DRAFT PR
git add .github/skills pr-readability-skill
git commit -m "Add humanize-issue and humanize-pr skills with validator and benchmark"
git push -u origin humanize-issues-prs
# then open a draft PR to main, paste landing/pr-body.md as the description, and link Epic #5951
```

## Why this wasn't auto-pushed

Creating a branch + PR in a real company repo is externally visible and hard to
undo, and it was requested while the requester was away. The work is staged and
verified; landing is one reviewed step (above) once someone confirms the target.

## Pre-landing verification (already green here)

- `python3 -m unittest discover -s tests` → **78 passed**
- issue + pr demos → **PASS**
- `evals/manifest.json` → **19/19 hashes match**
- Dogfooded PR body (`landing/pr-body.md`) → **PASS**
