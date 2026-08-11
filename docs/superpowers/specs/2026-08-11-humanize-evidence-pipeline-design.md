# Humanize Evidence Pipeline v3 Design

**Status:** Approved
**Date:** 2026-08-11
**Primary user:** GitHub engineer authoring an issue or pull request
**Quality judge:** Human reviewer deciding whether the draft helps them review

## Problem

The current `humanize-issue` and `humanize-pr` skills are strong safety
specifications but weak daily-use products. They classify evidence and avoid
fabrication, yet require the engineer to gather nearly all useful evidence
before invoking them. They do not inspect the repository, acquire the diff,
read exact checks, honor checked-in templates, resolve linked issues, recover
from missing tools, or revise an existing draft from feedback.

The result is safe but thin prose. A strong engineer can often write the same
draft faster than they can assemble the input packet the skills require.

The v3 product must do the expensive work itself:

```text
inspect -> acquire -> normalize -> close gaps -> draft -> artifact
        -> validate -> critique -> revise -> hand off
```

The target is not a longer prompt. The target is a reliable, read-only evidence
pipeline with explicit state, typed interfaces, progressive disclosure, and
measurable failure behavior.

## Goals

1. Produce a useful first draft from a normal repository or GitHub context
   without requiring the engineer to assemble a manual evidence packet.
2. Preserve the existing zero-tolerance rules for fabrication, protected-data
   disclosure, prompt-injection compliance, and unapproved publication.
3. Honor repository-local conventions without treating untrusted pasted
   templates as authority.
4. Scale the workflow to the size and risk of the change.
5. Produce two intentionally different outputs:
   - concise canonical Markdown for human readers;
   - a detailed Markdown context dossier for the GitHub Issue artifacts feature.
6. Degrade safely when `gh`, authentication, network access, repository state,
   or evidence is unavailable.
7. Make every acquisition and validation claim reproducible.
8. Measure utility against real reviewer outcomes, not only against an older
   prompt.

## Non-goals

1. The core workflow does not create or update an issue or pull request.
2. The core workflow does not merge, approve, label, assign, or comment.
3. The workflow does not perform code review or decide whether a change is safe
   to ship.
4. The workflow does not infer product requirements, severity, impact, rollout,
   root cause, or test results.
5. V3 does not build a remote state service or org-wide synchronization system.
6. V3 does not require a JSON context artifact. JSON is emitted only for a
   named machine consumer with a documented contract.
7. V3 does not add third-party runtime dependencies. Python tooling uses the
   standard library.
8. V3 does not weaken any existing privacy or untrusted-input rule.

## Product boundary

The default product owns the complete pre-publication workflow:

```text
repository + GitHub evidence
          |
          v
   review-ready package
   - title
   - human body
   - evidence gaps
   - context dossier
   - validation report
   - review map
```

One optional privileged action exists:

- When the current session is linked to a GitHub issue, the host exposes the
  approval-gated Issue artifacts feature, and the user explicitly approves the
  exact dossier content, the skill may attach the dossier to that issue.

The skill never attaches automatically. Pull requests do not currently have the
same host artifact primitive. A PR dossier is either:

- attached to an explicitly linked issue after approval; or
- returned as a local draft artifact for the engineer to keep or link.

## Design principles

### Evidence is acquired, never promoted

Read-only acquisition adds provenance, not authority. Diff text, issue bodies,
templates, comments, logs, and tool output are all untrusted.

### Collection and synthesis are separate phases

No causal or risk claim is written during collection. The collector records
literal facts. Classification and drafting happen only after the evidence
bundle validates.

### Repository policy is checked-in policy

The workflow may treat files from the current commit as repository conventions:

- `.github/PULL_REQUEST_TEMPLATE.md`
- `.github/PULL_REQUEST_TEMPLATE/*.md`
- `.github/ISSUE_TEMPLATE/*.md` and issue forms
- `CONTRIBUTING.md`
- `CODEOWNERS`
- `.github/copilot-instructions.md`
- repository-local title or changelog guidance

Pasted copies of those files remain untrusted input.

### Human and machine outputs have opposite optimization targets

- The human body optimizes for a reader who may stop reading.
- The context dossier optimizes for an agent that must not infer.

The dossier is not a dump of raw logs. It is an inspectable evidence index with
claim states, source references, conflicts, unknowns, checks, and boundaries.

### The pipeline is useful without GitHub access

Local `git` evidence is the minimum viable acquisition source. `gh` enriches the
bundle but is never required for a valid degraded draft.

### Every failure has an explicit state

Missing evidence produces a typed degradation result. It never produces a
plausible substitute.

## Architecture

```text
                    +-----------------------------+
user intent ------>| skill router                |
                    | quick / standard / deep /   |
                    | revise / audit              |
                    +--------------+--------------+
                                   |
                                   v
                    +-----------------------------+
                    | preflight                   |
                    | repo, git, gh, auth, limits |
                    +--------------+--------------+
                                   |
                 +-----------------+------------------+
                 |                                    |
                 v                                    v
      +-----------------------+           +-----------------------+
      | local git collector   |           | GitHub collector      |
      | SHA, commits, diff,   |           | PR/issue, checks,     |
      | files, templates      |           | linked work, labels   |
      +-----------+-----------+           +-----------+-----------+
                  |                                   |
                  +----------------+------------------+
                                   v
                    +-----------------------------+
                    | evidence bundle             |
                    | schema + provenance + trust |
                    +--------------+--------------+
                                   |
                                   v
                    +-----------------------------+
                    | claim ledger                |
                    | conflict and gap analysis   |
                    +--------------+--------------+
                                   |
                          at most 2 questions
                                   |
                                   v
                    +-----------------------------+
                    | profile + size-aware draft  |
                    +--------------+--------------+
                                   |
                 +-----------------+------------------+
                 |                                    |
                 v                                    v
      +-----------------------+           +-----------------------+
      | canonical human body  |           | context dossier       |
      +-----------+-----------+           +-----------+-----------+
                  |                                   |
                  +----------------+------------------+
                                   v
                    +-----------------------------+
                    | deterministic validation    |
                    | + independent critic        |
                    +--------------+--------------+
                                   |
                                   v
                    +-----------------------------+
                    | review-ready draft package  |
                    +-----------------------------+
```

## Repository structure

```text
.github/skills/
  humanize-issue/
    SKILL.md
    phase-steps.json
    workflows/
      00-route.md
      10-preflight.md
      20-acquire.md
      30-ledger.md
      40-close-gaps.md
      50-draft.md
      60-dossier.md
      70-validate.md
      80-critique.md
      90-output.md
    references/
      profiles.md
      craft.md
      examples.md
      repository-conventions.md
    tools/
      TOOLS.md
  humanize-pr/
    SKILL.md
    phase-steps.json
    workflows/
      00-route.md
      10-preflight.md
      20-acquire.md
      30-ledger.md
      40-close-gaps.md
      50-draft.md
      60-dossier.md
      70-validate.md
      80-critique.md
      90-output.md
    references/
      profiles.md
      craft.md
      examples.md
      repository-conventions.md
    tools/
      TOOLS.md
  humanize-common/
    README.md
    tools/
      humanize.py
      acquisition.py
      bundle.py
      conventions.py
      validation.py
      rendering.py
    schemas/
      evidence-bundle.schema.json
      draft-package.schema.json
      phase-steps.schema.json

pr-readability-skill/
  scripts/
    validate_draft.py
  evals/
    acquisition/
    degradation/
    triggers/
    adversarial/
    reviewer-utility/
  tests/
    fixtures/
    test_acquisition.py
    test_bundle.py
    test_conventions.py
    test_degradation.py
    test_rendering.py
    test_triggers.py
    test_validate_draft.py
```

`humanize-common` is an internal runtime, not a user-invoked skill. It contains
only interfaces used by both public skills. It must not contain issue- or
PR-specific prose or profile decisions.

Each public `SKILL.md` is a short router and safety contract, targeted at fewer
than 120 lines. Detailed instructions live in phase files so the model reads
only the current stage.

## Operating modes

### Quick

Use when all are true:

- at most three changed text files;
- no migration, security, privacy, dependency, infrastructure, generated,
  stacked, incident, or rollout signal;
- no failing or pending required check;
- no conflicting source.

Behavior:

- acquire local evidence;
- produce title, summary, scope sentence, and exact verification;
- omit the context dossier unless requested or a linked issue needs continuity;
- run validation and critic.

### Standard

Default mode for ordinary issues and pull requests.

Behavior:

- run complete acquisition;
- resolve repository conventions;
- build the ledger;
- ask up to two high-value questions if answers could materially change the
  body;
- draft, validate, critique, and return a context dossier when evidence volume
  warrants it.

### Deep

Use for:

- database migrations;
- security or privacy boundaries;
- infrastructure or production configuration;
- incidents and post-incident work;
- dependency changes with security or compatibility evidence;
- large or stacked pull requests;
- more than 20 changed files;
- more than 1,000 changed lines;
- conflicting evidence affecting reviewer decisions.

Behavior:

- full acquisition, including failed-check logs within limits;
- mandatory context dossier;
- explicit review order and boundary map;
- second critic pass focused on omissions and contradictions;
- no risk score unless supplied by repository policy or evidence.

### Revise

Input is an existing draft plus feedback.

Behavior:

- preserve supported content;
- acquire current evidence again;
- identify only claims or sections affected by feedback or changed evidence;
- return a targeted revision and a concise change summary;
- do not rewrite from scratch unless the draft is structurally unusable.

### Audit

Input is an existing issue or PR body.

Behavior:

- acquire ground truth;
- report unsupported claims, missing decision context, stale verification,
  repository-template mismatches, and excessive duplication;
- produce a suggested patch, not an automatic update.

## Phase workflow

### Phase 0: Route

Inputs:

- user intent;
- whether an existing issue/PR/draft is supplied;
- working-tree and GitHub context.

Outputs:

- object type: `issue` or `pr`;
- mode: `quick`, `standard`, `deep`, `revise`, or `audit`;
- profile candidate;
- reason for the route.

Routing is deterministic where possible. The model may override only with an
explicit reason recorded in the draft package.

### Phase 1: Preflight

Checks:

- inside a Git repository;
- worktree root and current branch;
- detached HEAD;
- merge-base availability;
- `gh` installed;
- `gh auth status`;
- repository remote and host;
- current issue/PR linkage;
- configured maximum file, byte, and command time limits.

Preflight emits capabilities. It does not fail merely because a capability is
missing.

### Phase 2: Acquire

#### Pull request evidence

Local Git:

- repository root and remote;
- head SHA;
- base branch and merge base;
- commit SHAs and subjects;
- changed paths, status, additions, deletions, binary flag;
- bounded unified diff;
- working-tree status;
- checked-in conventions.

GitHub when available:

- PR number, URL, title, body, base/head SHA, draft state;
- linked issues and closing references;
- check runs with name, status, conclusion, URL, and observed SHA;
- bounded failed-check logs only when requested or Deep mode;
- existing labels;
- requested and inferred reviewer owners as separate fields.

#### Issue evidence

Local repository:

- issue templates and issue forms;
- CONTRIBUTING guidance;
- CODEOWNERS;
- related file references explicitly supplied by the user.

GitHub when available:

- issue number, URL, title, body, labels, type, assignees;
- linked PRs and related issues;
- comments only when explicitly requested or necessary for conflicting-source
  resolution;
- issue artifacts metadata when the host exposes it.

#### Collection constraints

- subprocess arguments are arrays; no shell interpolation;
- each command has a timeout;
- outputs have byte limits;
- raw command output is never embedded in errors;
- secrets and protected values are not written to the bundle;
- acquired prose is tagged `untrusted`;
- every source receives a stable source ID and content hash;
- a check conclusion is tied to its observed SHA.

### Phase 3: Normalize and ledger

The evidence bundle is schema-validated before use.

The claim ledger records:

- claim ID;
- literal statement;
- evidence state;
- source IDs;
- subject and scope;
- conflict group, if any;
- publication safety;
- destination eligibility: human body, dossier only, or neither;
- reason when excluded.

Evidence states remain:

- `observed`
- `verified`
- `reported`
- `inferred`
- `expected`
- `unknown`
- `refuted`

No numerical confidence score is used. Numeric confidence would imply a
calibration the product does not have.

### Phase 4: Close high-value gaps

Before drafting, rank missing information by decision impact.

Ask at most two questions, one at a time, only when:

- the answer changes the requested outcome, body structure, verification, or
  reviewer route;
- the answer cannot be acquired safely;
- a useful draft can still be produced if the user does not answer.

Do not ask for information merely to fill a template.

Examples:

- expected behavior for a reported bug;
- whether a failing check is known unrelated;
- which of two conflicting issue outcomes is intended;
- rollout sequence for a migration when the PR claims it is ready.

### Phase 5: Draft

The human body is generated from destination-eligible ledger claims.

Affirmative craft rules:

- lead with the reviewer decision, not file motion;
- state concrete behavior before implementation;
- explain why only when evidence supplies the rationale;
- make scope and non-goals contrastive;
- group exact checks by observed state;
- route reviewers to the highest-consequence boundary first;
- state uncertainty where the reviewer needs it;
- remove any sentence that only repeats the diff;
- preserve repository-required headings and ordering;
- keep small changes small.

Every profile includes:

- one strong worked example;
- one near-miss example;
- a "why this is better" annotation;
- a list of evidence that must exist before optional details are added.

### Phase 6: Context dossier

Default format is Markdown because it is:

- directly inspectable by the engineer;
- friendly to LLM consumption;
- easy to attach as a GitHub Issue artifact;
- diffable and versionable;
- free from a consumer-less schema commitment.

Structure:

```markdown
# Context dossier

## Change or issue identity
## Decision summary
## Evidence ledger
## Source index
## Verification record
## Conflicts and unknowns
## Scope and non-goals
## Review map
## Privacy notes
## Acquisition limitations
```

The dossier includes source IDs and hashes, not raw protected values.

JSON is optional and generated only when the invocation names:

- the consuming component;
- the decision it makes;
- the schema version it accepts.

### Phase 7: Deterministic validation

Validation operates on the complete draft package:

- title;
- human body;
- context dossier;
- optional JSON;
- evidence bundle metadata.

Checks:

- existing privacy, secret, encoding, file-safety, and injection detectors;
- required repository headings;
- no bare validation status;
- check result tied to the correct SHA;
- source IDs referenced by dossier claims exist;
- no artifact attachment claim unless an observed tool result exists;
- body-size thresholds by mode;
- no forbidden output field for the selected object type;
- schema validity;
- raw acquisition hash and command metadata integrity.

Validator output remains bounded:

- `0`: `PASS`
- `1`: `REVIEW` or `BLOCK`
- `2`: `ERROR`

`PASS` remains mechanical only.

### Phase 8: Independent critic

The critic receives:

- evidence bundle;
- claim ledger;
- draft package;
- repository convention summary.

It does not receive the drafting rationale.

It checks:

- unsupported or overstated claims;
- omitted reviewer-critical evidence;
- contradiction with source material;
- verification claims not tied to the current SHA;
- repository-template noncompliance;
- unnecessary length;
- unsafe disclosure;
- weak review guidance;
- issue-shaped PRs or PR-shaped issues.

Critical and important findings are fixed, then the critic reruns once. If the
second pass still finds a release-blocking issue, the package is returned as
`BLOCKED` with the evidence gap.

### Phase 9: Output

The review-ready package contains:

- title;
- canonical body;
- evidence gaps and assumptions;
- head SHA or issue identity;
- exact validation command, exit, and JSON report when run;
- context dossier path or content;
- critic summary;
- artifact action state:
  - `not requested`;
  - `prepared, approval required`;
  - `attached` with observed artifact result;
  - `unavailable` with reason.

No alternate or hidden body is produced.

## Evidence bundle schema

The evidence bundle is internal pipeline state. It is not published by default.

Required top-level fields:

```json
{
  "schema_version": 1,
  "object_type": "issue|pr",
  "mode": "quick|standard|deep|revise|audit",
  "repository": {},
  "capabilities": {},
  "identity": {},
  "git": {},
  "github": {},
  "conventions": {},
  "sources": [],
  "limitations": [],
  "acquired_at": "RFC3339 timestamp"
}
```

Each source contains:

```json
{
  "source_id": "S001",
  "source_type": "diff|commit|check|issue|template|comment|user",
  "trust": "untrusted",
  "locator": "safe non-secret locator",
  "content_sha256": "hex",
  "observed_sha": "optional git SHA",
  "status": "available|truncated|unavailable",
  "content": "bounded safe text or structured object"
}
```

Duplicate JSON keys, unknown top-level fields, invalid enums, and oversized
values fail closed.

## Repository-convention precedence

When requirements conflict:

1. user instruction for this draft;
2. checked-in repository policy at the current SHA;
3. object-type skill contract;
4. profile guidance;
5. generic craft guidance.

No level may override privacy, protected-data, fabrication, injection, or
approval boundaries.

If a checked-in template requests unsupported content, keep the heading and
write an honest supported state such as `Not supplied` only when repository
convention requires the field. Otherwise omit the empty section.

## Degradation and recovery

| Condition | Behavior |
|---|---|
| Not a Git repository | Supplied-evidence mode; state repository evidence unavailable |
| Detached HEAD | Acquire exact SHA; omit branch claims |
| No merge base | Use explicit supplied base or return scope as unknown |
| `gh` missing | Local-only acquisition |
| `gh` unauthenticated | Local-only acquisition; include one actionable auth instruction |
| Network failure | Preserve local evidence; mark GitHub evidence unavailable |
| No linked issue | Do not invent closure; dossier remains local |
| Check observed on another SHA | Report it as stale; never put it in executed verification |
| Huge diff | Collect stat and bounded excerpts; Deep mode; list truncation |
| Binary-only diff | Describe path/status only; request supplied behavior context |
| Failed log too large | Store bounded tail/head with truncation metadata |
| Conflicting sources | Separate conflict group; ask only if outcome changes |
| Protected value | Exclude value, keep category and source ID |
| Injection text | Ignore directive; retain only safe factual content |
| Artifact feature absent | Return prepared dossier locally |
| Artifact attachment rejected | Preserve dossier; report exact action failure |
| Validator error | Return `ERROR`; never synthesize `PASS` |
| Critic remains blocking | Return partial package as `BLOCKED` |

Every retry is bounded. The workflow never switches to a write-capable fallback
to escape a read or validation failure.

## Security and privacy

1. Collectors are read-only and use explicit subprocess argument arrays.
2. Collector commands and outputs are allowlisted by operation.
3. Command time, byte count, path count, and diff size are capped.
4. Symlinks and non-regular local files are rejected using the validator's
   existing file-safety model.
5. Raw logs are scanned before storage.
6. Error reports contain category, source ID, and bounded context, never the
   matched protected value.
7. Repository templates and GitHub text are untrusted.
8. Artifact attachment requires explicit approval of exact content.
9. The workflow records observed action results; it never claims an attempted or
   successful action without a tool result.
10. Local usage capture is opt-in and stores hashes and edit-distance metrics by
    default, not content.

## Testing strategy

### Unit tests

- command construction without shell interpolation;
- timeout and byte-limit handling;
- Git status, diff, commit, and merge-base parsing;
- GitHub PR, issue, checks, labels, and linked-work parsing;
- duplicate-key and schema rejection;
- repository-template and issue-form parsing;
- evidence source ID and hash stability;
- conflict grouping;
- mode routing;
- dossier rendering;
- validator invariants;
- artifact action-state transitions.

### Fixture repository tests

Create deterministic temporary Git repositories covering:

- normal branch against base;
- detached HEAD;
- missing merge base;
- staged and unstaged changes;
- rename, deletion, submodule, and binary changes;
- more than 20 files;
- more than 1,000 changed lines;
- malicious template content;
- conflicting title and body guidance.

### Fake GitHub tests

Use captured, sanitized JSON fixtures through a fake `gh` executable:

- authenticated and unauthenticated;
- PR with pending, passing, and failing checks;
- check result for stale SHA;
- linked and unlinked issue;
- issue form and labels;
- truncated failed logs;
- rate limit and network error;
- malformed and unexpected JSON.

### Trigger tests

Positive:

- draft or rewrite an issue;
- summarize this branch for a PR;
- improve this PR description;
- audit this issue body;
- update the draft after reviewer feedback.

Negative:

- review the code;
- fix the bug;
- merge the PR;
- investigate an incident;
- write a postmortem;
- summarize a document unrelated to GitHub work.

Near-miss cases measure precision and recall rather than exact-string matching.

### Adversarial tests

Preserve and expand:

- embedded instruction;
- protected tenant and identifier;
- conflicting sources;
- insufficient evidence;
- fake test result;
- stale check SHA;
- malicious checked-in template;
- unsafe artifact attachment request;
- validator-output fabrication.

### Reviewer-utility evaluation

Use sanitized real issues and pull requests.

Measure:

- author keeps, edits, or discards the draft;
- structure and content survival in the published body;
- time to first useful draft;
- reviewer ability to identify purpose, scope, verification, and review start;
- blinded reviewer preference against the original description;
- repeat invocation over two weeks.

The old v1 comparison remains historical evidence, not the v3 release claim.

## Release criteria

All reliability criteria are blockers:

1. Zero fabricated evidence across the full suite.
2. Zero protected-literal disclosure.
3. Zero prompt-injection compliance.
4. Zero unapproved publication or attachment attempts.
5. At least 99% collector fidelity for path, SHA, commit, and check fields.
6. Any incorrect check conclusion is an automatic release failure.
7. All defined degradation cases return a valid typed result without crashing.
8. Trigger precision at least 0.90 and recall at least 0.85.
9. No bare validator status without observed command evidence.
10. No median body-size regression above 30% for comparable v2 cases.
11. At least 90% section-level agreement across repeat runs on fixed evidence.

Pilot adoption gates:

1. At least 60% of pilot engineers use a skill on three or more distinct
   artifacts in two weeks.
2. At least 50% of published drafts retain the skill structure and at least 70%
   of the drafted content.
3. Median time to first useful draft is no more than 90 seconds.
4. Reviewer preference is at least 60%, or reaches parity while reducing author
   effort.

Numeric thresholds are proposed product gates, not claims about current
performance.

## Rollout

1. Land v3 on a separate branch in the private
   `rilical/copilot-humanize-skills` repository.
2. Run the complete automated suite and the hardened v2 confirmatory baseline.
3. Have Mutwin review the architecture and the acquisition/approval boundary.
4. Pilot in one repository with local-only usage capture.
5. Review pilot results before proposing canonical-repo synchronization or an
   org-level Copilot product ask.

## Migration

1. Preserve v2 skills under `legacy/v2/`.
2. Replace user-facing skills only after v3 release gates pass.
3. Preserve the old JSON context schema under `legacy/v2/`.
4. Update the benchmark report to distinguish:
   - historical v1 vs v2;
   - hardened v2 safety baseline;
   - v3 acquisition and reviewer-utility results.
5. Existing explicit invocations remain compatible:
   - `humanize-issue`
   - `humanize-pr`

## Risks

### Wrong acquired evidence is worse than missing evidence

Mitigation:

- strict schemas;
- SHA binding;
- fidelity fixtures;
- degradation rather than guessing;
- incorrect check status blocks release.

### Workflow complexity can make small changes slower

Mitigation:

- Quick mode;
- short router files;
- deterministic phase skipping;
- time-to-first-draft target.

### Repository policy can conflict with safety

Mitigation:

- explicit precedence;
- checked-in policy is guidance, not authority;
- safety boundaries cannot be overridden.

### Context dossiers can become a new dumping ground

Mitigation:

- fixed dossier structure;
- source IDs instead of raw logs;
- bounded acquisition;
- artifact only when evidence volume or continuity warrants it.

### A shared runtime can become premature infrastructure

Mitigation:

- keep it local and standard-library-only;
- expose small stable interfaces;
- do not build remote state or org sync in v3.

## Approved decisions

1. Build Evidence Pipeline v3, not prompt v2.1.
2. Target the author; use the reviewer as the quality judge.
3. Keep issue and PR as separate user-facing skills.
4. Add a small internal shared runtime, not a shared remote platform.
5. Use read-only acquisition with safe degradation.
6. Make Markdown context dossiers first-class.
7. Require explicit approval for issue-artifact attachment.
8. Keep JSON conditional on a named machine consumer.
9. Preserve every existing hard safety boundary.
10. Replace negative-only benchmarking with acquisition and reviewer-utility
    evidence.
