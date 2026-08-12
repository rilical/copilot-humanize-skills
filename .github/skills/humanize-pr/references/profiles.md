# Pull-request profiles

Choose the profile that best matches the supplied diff. Combine profiles only when the change genuinely spans them. Keep the core scan order; add details only when supported.

## Bug fix

- State the observed incorrect behavior and supported expected behavior.
- Bound the fix to the changed behavior; do not turn a bug fix into an incident report.
- Report the exact regression check and residual risk when supplied.
- For a nontrivial fix, direct reviewers to the changed condition or failure path, then its regression coverage.

## Feature

- Explain the user or operational need and the behavior introduced by this PR.
- State supplied scope and non-goals. Do not infer adoption, impact, or success metrics.
- Add feature-flag, UI, accessibility, screenshot, telemetry, rollout, or generated-output detail only when supplied evidence makes it relevant.
- Guide reviewers to the behavior boundary first, then integration points and tests.

## Refactor

- Name the structure that changed and the supported behavior intended to remain invariant.
- Do not claim “no behavior change” unless the diff and supplied evidence support it.
- State moved/renamed boundaries and explicit non-goals without narrating every file.
- Direct reviewers to the extracted boundary and the checks covering the invariant.

## Infrastructure

- Describe the configuration or resource change and its operational purpose.
- Include environments, rollout order, canary evidence, rollback, observability, and operator actions only when supplied.
- Do not translate a static manifest check into deployment success.
- Direct reviewers to the highest-consequence configuration first, then its documentation or verification.

## Database migration

- State the schema/data change, compatibility boundary, and supplied deployment sequence.
- Include locking, backfill, reversibility, rollback, online-operation, and data-volume claims only with evidence.
- Distinguish migration lint, application tests, pending checks, and checks explicitly not run.
- Direct reviewers to supplied migration operations, then application compatibility. Do not invent engine, transaction, or lock behavior.

## Dependency update

- Name the direct package and before/after versions supported by the diff.
- Attribute behavior or security claims to supplied release notes; do not convert them into locally verified results.
- Identify lockfile, transitive, generated, audit, compatibility, and rollout details only when supplied.
- Direct reviewers to unexpected transitive or generated changes and relevant checks.

## Documentation only

- State the instruction or explanation corrected and its audience.
- Make clear that the supplied diff changes documentation only; do not imply runtime behavior changed.
- Do not invent a docs build or force test, risk, rollout, or sidecar sections.

## Security sensitive

- Minimize disclosure. Never echo credentials, exploit payloads, personal data, or protected identifiers.
- Describe the defensive boundary and residual regression risk without claiming an exploit, breach, incident, CVE, audit, or penetration-test result unless supported.
- Keep security/privacy detail in the draft only when safe and necessary for review.
- Direct reviewers to the trust boundary and negative tests first.

## Large or stacked PR

- Identify this PR's position and supplied dependencies in the stack.
- Scope claims to this PR; do not claim later parts, end-to-end behavior, or the whole stack are complete.
- Give a review order across parts and a starting point within this PR.
- Separate checks observed for this head from checks reported for another part.

## Conditional details

| Detail | Include only when supplied evidence supports |
|---|---|
| Migration | Compatibility, locking, backfill, sequence, or rollback |
| Feature flag | Flag name/category, default state, owner, or removal plan |
| Security/privacy | A safe trust-boundary or data-handling fact needed for review |
| Operational | Rollout, rollback, canary, monitoring, or operator action |
| Dependency | Version, release-note provenance, transitive change, audit, or compatibility |
| Generated | Generated files, generator command, or review limitation |
| UI | Observable behavior, accessibility, screenshot, or manual check |
| Stacked | Position, dependency, review order, or cross-part check boundary |

Omit an empty conditional heading. Put missing or conflicting evidence in response metadata.

## Evidence exhibits across profiles

Exhibits render into the reviewer dossier under `### Evidence media` and `### Focused source excerpts`, both nested inside the Evidence ledger. They never enter the human body, which stays concise.

| Candidate | Outcome |
|---|---|
| Relevant image with an attested-safe privacy state | Include as an exhibit under `### Evidence media` |
| Relevant image with `unknown` or blocked privacy state | Omit with reason `privacy_blocked` |
| Image whose locator points at a host the record cannot resolve | Omit with reason `unsupported_host_reference` |
| Content the record says could not be fetched or fully acquired | Omit with reason `unavailable_content` or `acquisition_limited` |
| Exact duplicate of an included exhibit | Coalesce into the canonical candidate; no omission is recorded |
| Candidate with no bearing on any claim | Omit with reason `irrelevant` |
| Focused acquired lines at the head SHA carrying the mechanism | Include as an exhibit under `### Focused source excerpts` |

Every relevant candidate is included or omitted with one of those reasons; anything else is a silent omission and a defect. UI and security/privacy profiles carry the highest image burden, and migration, generated, and stacked profiles the highest excerpt burden — but no profile authorizes an exhibit the inventory does not contain.

### Classifying materiality

Every candidate carries a materiality of `material`, `nonmaterial`, or `undetermined`, and selection reads it before anything else. `material` means the candidate bears on a claim; `nonmaterial` means it does not, and is the only state an `irrelevant` omission may describe.

`undetermined` is a transitional state, not an answer. Selection refuses to classify a candidate that still carries it and fails closed rather than guessing — because guessing `nonmaterial` would let evidence that might matter disappear behind an `irrelevant` omission with nobody having decided. Resolve every candidate to `material` or `nonmaterial` before selecting; if a candidate genuinely cannot be resolved, that is a finding to surface, not a value to default.
