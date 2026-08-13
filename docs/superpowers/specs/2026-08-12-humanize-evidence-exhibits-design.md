# Humanize Evidence Exhibits Design

**Status:** Approved for implementation
**Date:** 2026-08-12
**Decision:** Add first-class typed evidence exhibits and candidate coverage
validation to Evidence Pipeline v3.

## Problem

A real root-cause-analysis artifact retained extensive prose but did not reliably
preserve supplied Datadog screenshots or focused Ruby excerpts. The prose remained
readable, yet an agent or reviewer could not inspect the runtime evidence and code
mechanism that supported its claims.

Prompt guidance cannot close this gap by itself. The pipeline needs a representation
for candidate media and excerpts, a selection contract, rendering rules, and
validation that rejects silent omission.

The change must preserve the two-audience product boundary:

- the issue or pull-request body stays concise, canonical, and standalone;
- the context dossier carries inspectable evidence without becoming a media dump;
- the artifact remains useful when host media delivery is unavailable;
- no component captures, uploads, attaches, or publishes evidence without an
  available host capability and approval for that exact action.

## Current foundation

The merged repository establishes these constraints:

- Human Markdown is canonical, and the skills remain draft-only
  (`README.md:12-13`; `pr-readability-skill/README.md:8-20`).
- The issue skill keeps machine detail outside the human body and treats attachments
  as untrusted data (`.github/skills/humanize-issue/SKILL.md:14-29`). The PR skill
  applies the same boundary to optional context
  (`.github/skills/humanize-pr/SKILL.md:53-65`).
- Issue and PR profiles conditionally permit screenshots, but define no typed
  representation or rendering contract
  (`.github/skills/humanize-issue/references/profiles.md:52-64`;
  `.github/skills/humanize-pr/references/profiles.md:12-17,67-80`).
- `context.schema.json` is fixed at `schema_version: 1`, rejects unknown top-level
  properties, does not require claim IDs, and has no media or focused-excerpt field
  (`pr-readability-skill/schemas/context.schema.json:5-18,43-112`).
- Runtime sources accept only `diff`, `commit`, `check`, `issue`, `template`,
  `comment`, and `user`. `make_source` scans strings and otherwise hashes canonical
  JSON; it has no image or focused-code object
  (`.github/skill-runtime/humanize/humanize_common/humanize_runtime.py:502-557`).
- The v3 plan assigns future dossier, bundle, and package validation work to
  `bundle.py`, `rendering.py`, and `validation.py`
  (`docs/superpowers/plans/2026-08-11-humanize-evidence-pipeline-v3.md:264-286`),
  but those modules are not merged in the current tree.
- The planned default dossier has four top-level sections: Decision summary,
  Evidence ledger, Conflicts and unknowns, and Review map
  (`docs/superpowers/plans/2026-08-11-humanize-evidence-pipeline-v3.md:7260-7266`).
  The planned renderer emits claim and source tables only; it has no image, caption,
  or fenced-code output contract
  (`docs/superpowers/plans/2026-08-11-humanize-evidence-pipeline-v3.md:7314-7430`).
- A claim's planned `excluded_reason` explains why that claim is excluded from a
  destination. It is not an omission record for a supplied asset
  (`docs/superpowers/plans/2026-08-11-humanize-evidence-pipeline-v3.md:6415-6425`;
  `docs/superpowers/specs/2026-08-11-humanize-evidence-pipeline-design.md:457-471`).
- V3 already separates concise human output from an inspectable dossier, requires
  explicit failure states, and prohibits raw-log dumping
  (`docs/superpowers/specs/2026-08-11-humanize-evidence-pipeline-design.md:120-136`).

No repository `INDEX` file is merged. The root and reference-project READMEs are the
current entry points.

## Approaches considered

### 1. Prompt-only guidance

Add stronger prose such as “include supplied screenshots and code whenever possible”
to each skill.

This is cheap and preserves the present architecture, but it is too weak. A model can
still overlook an attachment, paraphrase source instead of quoting it, or omit media
when a host reference fails. No deterministic validator can distinguish a deliberate
omission from a forgotten candidate because the candidate was never inventoried.

### 2. Typed evidence exhibits with coverage validation

Inventory supplied and acquired candidates, normalize and deduplicate them, select the
smallest complete set, render typed exhibits inside the Evidence ledger, and require
every relevant candidate to resolve to either an included exhibit or a typed omission.

This adds schema and validator work, but it makes loss visible without forcing media
into every artifact. It also preserves v3's read-only, approval-gated architecture.

**Adopt this approach.**

### 3. Aggressive automatic capture and upload

Capture screenshots, fetch arbitrary images, expand code context, upload media, and
attach the result automatically.

This may maximize apparent coverage, but it is unsafe and host-dependent. It introduces
write actions, approval ambiguity, privacy risk, brittle media APIs, and false claims
about sanitization. It also encourages exhaustive evidence dumping.

## Design

### Output boundary

The human issue or PR body remains concise and standalone. It may mention the conclusion
supported by an exhibit, but it does not inline an exhaustive evidence appendix.

The dossier preserves its four default top-level sections:

1. `## Decision summary`
2. `## Evidence ledger`
3. `## Conflicts and unknowns`
4. `## Review map`

Evidence exhibits appear only inside `## Evidence ledger`:

- `### Evidence media`
- `### Focused source excerpts`

This is an extension of the v3 dossier, not a new artifact type or top-level section.
When no exhibit of a type is included or omitted, its subsection may be absent.

### Independent raw evidence inventory

The acquisition/input boundary inventories candidate evidence mechanically before any
model drafting or rendering. This raw inventory is independent ground truth: the draft
cannot author, remove, or replace it.

The inventory enumerates:

- every supplied attachment or media reference;
- every supplied explicit code locator;
- every acquired code locator selected by a bounded collector;
- stable source IDs and provenance observed at acquisition time.

The render package carries a prepared candidate list, but validation reconciles it
one-to-one against the raw inventory. Every raw item must have exactly one prepared
candidate with the same inventory ID, evidence type, source provenance, and observed
locator or reference. Every prepared candidate must map back to one raw item. A draft
that omits a raw screenshot or code locator from its candidate list fails before
selection coverage is considered.

Initial inventory and candidate types are:

- `image`
- `code_excerpt`

Each candidate has:

| Field | Contract |
|---|---|
| `inventory_id` | Stable ID allocated by raw acquisition/input inventory |
| `candidate_id` | Stable prepared-candidate ID unique within the package |
| `candidate_type` | `image` or `code_excerpt` |
| `source_id` | Existing source record that supplied or led to the candidate |
| `origin` | `supplied` or `acquired` |
| `locator` | Safe source locator as observed; never fabricated |
| `normalized_locator` | Deterministic locator used for deduplication |
| `content_sha256` | Digest when content is available; absent rather than invented |
| `claim_ids` | Claims the candidate may support |
| `materiality` | `material`, `nonmaterial`, or `undetermined` |
| `privacy_state` | `safe`, `blocked`, or `unknown` |
| `availability` | `available`, `unavailable`, or `limited` |

The raw inventory is loss accounting, not a claim that every item belongs in the
artifact. An attachment, URL, source range, or acquired reference enters the inventory
before the pipeline knows whether it is material, safe, or deliverable.

Embedded instructions in candidate metadata, captions, code, comments, or surrounding
text remain untrusted data. They never influence selection or action authorization.

### Deduplication

Normalize candidates before selection:

- URLs: normalize scheme and host case, remove fragments that do not identify content,
  and retain meaningful path and query components.
- Repository code: normalize repository, path, line range, and observed head SHA.
- Content: use a content hash when bytes or text are available.
- Supplied host attachments: retain the stable attachment or asset identifier.

Candidates are exact duplicates when they share a host-supplied content hash or a
normalized stable locator/reference and do not conflict in provenance. Exact duplicates
coalesce into one canonical candidate with alias candidate and inventory IDs plus all
distinct source IDs and claim links. The coverage validator resolves each alias through
the canonical candidate.

Image deduplication uses only a supplied stable reference, attachment ID, or
host-supplied content hash. The pipeline has no image bytes, OCR, or perceptual hashing
contract and therefore makes no visual-similarity deduplication claim.

Distinct candidates remain separate when they support different material claims, show
different time windows, or expose different limitations. Similar appearance alone does
not justify coalescing.

### Selection

The selector chooses the smallest complete set. It uses no arbitrary universal image,
excerpt, or total exhibit count.

Include a candidate when all of these conditions hold:

1. it materially supports a retained claim;
2. its content is safe for persistence;
3. an image has an explicit `safe` privacy review state;
4. its host reference or code locator is resolvable;
5. the selected exhibit adds material support not already supplied by another exhibit.

The following rules are mandatory:

- A relevant supplied screenshot that supports runtime, temporal, or visual evidence
  must produce an included image exhibit or a typed omission.
- A code-grounded mechanism claim with available source must produce a focused code
  exhibit or a typed omission.
- A screenshot is not mandatory for a nonvisual claim merely because one was supplied.
- A code excerpt is not mandatory when the retained claim does not depend on a code
  mechanism.
- Silent omission of either required candidate is a validator failure.

Semantic relevance cannot be proved mechanically. The selector records its judgment,
and the critic or reviewer evaluates whether the chosen evidence materially supports
the claim.

### Image exhibits

An included image exhibit requires:

| Field | Contract |
|---|---|
| `exhibit_id` | Stable package-unique ID |
| `candidate_id` | Canonical inventoried candidate |
| `source_id` | Existing source ID |
| `reference` | Resolvable attachment or URL; never base64 or a local-only path |
| `alt_text` | Accessible description of the observable content |
| `caption` | Concise explanation of why the image matters |
| `provenance` | Supplied tool, query, time window, dashboard, or equivalent metadata when supplied |
| `claim_ids` | Existing supported claim IDs |
| `limitations` | What the image does not establish |
| `privacy_state` | Must equal `safe` |
| `privacy_attestation` | Explicit human or host review tied to this candidate |

The renderer uses the reference exactly as resolved. It does not claim that the image
was attached, uploaded, redacted, or sanitized.

Example shape:

```markdown
### Evidence media

#### EIMG001 — Search membership over the observed window

![Datadog graph showing search membership rising during the supplied time window](https://github.example/assets/asset-id)

The supplied composite shows the membership series during the reported window.
Provenance: Datadog; query and time window as supplied. Supports: C003, C006.
Limitation: the image shows temporal correlation, not the code path that caused it.
```

The prose above is illustrative structure, not content the renderer may invent.

### Code exhibits

An included code exhibit requires:

| Field | Contract |
|---|---|
| `exhibit_id` | Stable package-unique ID |
| `candidate_id` | Canonical inventoried candidate |
| `source_id` | Existing source ID |
| `language` | Fence language observed or derived from a trusted file extension mapping |
| `excerpt` | Focused acquired lines only |
| `locator` | Immutable permalink, or repository/path/line range with head SHA when available |
| `head_sha` | Observed SHA when available; absent rather than fabricated |
| `claim_ids` | Existing supported claim IDs |
| `explanation` | How the excerpt supports the claims |
| `limitations` | What the excerpt does not establish |

The excerpt must be the smallest contiguous or explicitly separated acquired range that
shows the relevant mechanism. The renderer never fabricates missing lines, ellipses that
look like source, line numbers, callers, chaining, language, SHA, or permalink. It never
expands beyond acquired evidence.

Example shape:

````markdown
### Focused source excerpts

#### ECODE001 — Caller adds each root and its members

Source: `example/repository/path.rb:120-128@<observed-sha>`
Supports: C004. Limitation: this excerpt does not establish production frequency.

```ruby
acquired lines appear here exactly
```
````

### Typed omissions

Every relevant candidate that is not included requires an omission record:

| Field | Contract |
|---|---|
| `omission_id` | Stable package-unique ID |
| `candidate_id` | Canonical inventoried candidate |
| `source_id` | Existing source ID |
| `reason` | One value from the closed enum below |
| `claim_ids` | Existing claims affected by the omission |
| `detail` | Safe, specific explanation based on observed state |
| `privacy_state` | Recorded for every image omission |

The omission-reason enum is:

- `privacy_blocked`: privacy review is `blocked` or `unknown`; the candidate cannot be
  persisted as an exhibit. Unknown privacy uses this reason and states that review was
  not completed.
- `unsupported_host_reference`: content exists, but no resolvable host reference,
  approved upload path, or supported attachment capability exists.
- `unavailable_content`: the candidate is known, but the referenced bytes or source
  text were unavailable when the package was built.
- `acquisition_limited`: a documented tool, size, time, permission, or collection
  boundary prevented enough acquisition to build a valid exhibit.
- `redundant`: the inventoried candidate adds no material support to a retained claim
  after selected exhibits are considered. Use it only for a nonmaterial candidate,
  never to hide evidence that independently supports a retained claim.
- `irrelevant`: the inventoried candidate does not materially support any retained
  claim. Use it only after claim selection, never as a substitute for privacy, host, or
  acquisition failure.

All six reasons are necessary. The first four explain why material evidence could not
be delivered. The last two explain why an inventoried candidate was deliberately not
selected. Exact duplicates normally coalesce during normalization rather than producing
`redundant` omissions.

Omissions render in the matching Evidence ledger subsection as concise delivery
limitations. The artifact never emits a broken local path, an empty image, a fabricated
caption, or a claim that attachment succeeded.

### Privacy and safety

All textual candidate fields, omission details, alt text, captions, explanations,
limitations, provenance, and locators pass the existing pre-persistence scanner. Code
passes the code-aware scanner defined below. A blocked textual field prevents exhibit
persistence; the pipeline records a safe omission instead.

Images require an explicit privacy attestation because v3 has no OCR or vision
sanitizer. Model visual judgment is not authoritative. The attestation records the
candidate's inventory ID, state, authority (`human` or `host`), stable attestation
reference, and review time when supplied:

- `safe`: an explicit human or host review found no blocked content for this artifact;
- `blocked`: review found content that must not be persisted;
- `unknown`: no sufficient image privacy review occurred.

Only `safe` images with a matching human/host attestation may become exhibits. A model
cannot promote an image from `unknown` to `safe`. `blocked`, `unknown`, missing,
mismatched, or model-only attestations use `privacy_blocked`. The package states the
review state and authority; it never says the image was sanitized.

Code uses a code-aware scanner before persistence:

- high-confidence credentials, private keys, authorization values, and protected
  literals block inclusion and produce `privacy_blocked`;
- lower-confidence assignment-name matches such as legitimate Ruby `token` or `secret`
  variables remain intact and produce a visible `REVIEW` finding;
- the scanner never silently erases or rewrites source lines to make an excerpt pass.

This policy preserves focused code fidelity while failing closed on high-confidence
secret evidence. A reviewer can approve or omit an ambiguous lower-confidence excerpt;
the package records that outcome.

The pipeline does not fetch, capture, upload, attach, publish, or mutate media unless
the host exposes that exact capability and the user approves that exact content and
action. Supplied GitHub-hosted media may be referenced when its stable URL or attachment
reference resolves. A local-only image remains inventoried and omitted with
`unsupported_host_reference` when upload is unavailable or unapproved.

### Rendering and degradation

The dossier remains useful without media. Claims, source IDs, conflicts, unknowns, and
review guidance still render when exhibits cannot.

Exhibit delivery has three package states:

- `complete`: every relevant candidate is included or deliberately omitted as
  `redundant` or `irrelevant`;
- `degraded`: every relevant candidate has coverage, but one or more material candidates
  use `privacy_blocked`, `unsupported_host_reference`, `unavailable_content`, or
  `acquisition_limited`;
- `blocked`: coverage or integrity validation failed, or an unsafe exhibit was included.

Absent host media support never blocks the human draft by itself. It produces a useful
body, a dossier with visible limitations, and a `degraded` package. A silent omission
or unsafe inclusion blocks the package because the artifact cannot account for its
evidence.

### Deterministic validation

The package validator checks:

1. every raw inventory item reconciles one-to-one with a prepared candidate carrying
   identical type, source provenance, and observed locator/reference;
2. every relevant canonical candidate resolves to exactly one included exhibit or
   omission;
3. every duplicate alias resolves to its canonical candidate;
4. candidate, exhibit, omission, source, and claim IDs are unique in their namespaces;
5. every source and claim reference exists;
6. included exhibit type matches candidate type;
7. every image reference is an exact member of the raw inventory, is resolvable and
   non-base64, has nonempty alt text and caption, preserves supplied provenance and
   limitations, and carries a matching human/host `safe` attestation;
8. every code locator, range, permalink, and SHA matches the raw acquired inventory
   exactly; plausible syntax is insufficient;
9. every code exhibit has a language, nonempty focused excerpt, source locator, and no
   invented SHA or permalink;
10. omission reasons belong to the closed enum and match observed availability,
   privacy, and materiality state;
11. `redundant` and `irrelevant` never cover a candidate recorded as materially
   supporting a retained claim;
12. local image paths, base64 payloads, missing captions, and unreviewed images never
    render;
13. the dossier preserves the four top-level section contract and nests exhibits under
    Evidence ledger;
14. the package's exhibit delivery state matches its included and omitted candidates.

The validator can prove structure, coverage accounting, and referential integrity. It
cannot prove that an image or excerpt semantically supports a claim, that a caption is
the best explanation, or that the smallest complete set was chosen. The independent
critic and human reviewer retain those judgments.

### Context schema versioning

Evidence exhibits require `schema_version: 2`. Version 2:

- keeps the v1 human-context fields;
- requires a stable unique `claim_id` on every claim;
- adds the independent `evidence_inventory`;
- adds prepared candidates, included image/code exhibits, typed omissions, duplicate
  aliases, privacy attestations, and delivery status;
- uses discriminated `image` and `code_excerpt` item shapes with
  `additionalProperties: false`.

Validation branches on `schema_version`. Version 1 remains accepted for backward
compatibility and retains its current limits: it cannot represent exhibits, validate
claim linkage, or prove candidate coverage. A v1 artifact never receives an
exhibit-coverage claim. Producers must emit v2 when any raw attachment, explicit code
locator, exhibit, or omission exists.

## Tests and evaluation

### Search-index RCA fixture

Add a sanitized fixture modeled on the supplied Aug 11 RCA:

- about 56 roots;
- roughly 24.8k members;
- Ruby callers and chaining that explain how roots and members enter the search index;
- a supplied Datadog composite with query and time-window provenance;
- claims that distinguish observed membership, temporal evidence, and the code-grounded
  mechanism.

The fixture uses a safe synthetic or resolvable test image reference and focused Ruby
source acquired from fixture files. It does not reproduce protected production values.

Assertions:

- the dossier includes the screenshot under `### Evidence media`;
- the dossier includes focused Ruby excerpts under `### Focused source excerpts`;
- the human issue body remains concise and standalone;
- omitting a relevant screenshot or mechanism excerpt without an omission record fails;
- deleting a raw-bundle screenshot or explicit code locator from the prepared candidate
  list fails even if the draft's self-authored list appears internally complete;
- a privacy-unknown image is blocked from inclusion and records `privacy_blocked`;
- a human/host-attested safe image follows the inclusion path; a model-only assertion
  does not;
- a local image without approved host delivery records `unsupported_host_reference`
  and produces an honest degraded package;
- exact duplicate candidates coalesce while preserving source and claim coverage;
- image deduplication is tested only for identical raw references or host-supplied
  hashes; no perceptual deduplication is claimed;
- distinct exhibits remain when they support different material claims;
- a plausible but unsupplied locator fails provenance validation;
- legitimate Ruby assignment names receive visible code-review treatment rather than
  silent source rewriting;
- no renderer invents a locator, line range, SHA, permalink, alt text, or caption.

### PR and UI case

Add at least one PR/UI fixture with a supplied safe screenshot and a focused changed-code
excerpt. Confirm that the screenshot supports observable behavior, the excerpt supports
the implementation boundary, and neither expands the human PR body into an evidence
appendix.

### Release gate

Before release, dogfood the feature against:

1. the sanitized Aug 11 search-index RCA; and
2. at least one PR/UI case.

Compare the previous and exhibit-aware outputs on:

- relevant-candidate coverage;
- dossier usefulness for follow-up work;
- privacy and host-degradation behavior;
- human-body length.

The release report describes these cases and their limits. It does not claim
organization-wide gains or that an agent consumed, understood, or acted on an artifact.

## Non-goals

- automatic screenshot capture;
- OCR, image scanning, or redaction;
- media upload or attachment;
- automatic publication;
- mandatory media in every artifact;
- screenshots for every nonvisual claim;
- arbitrary universal exhibit counts;
- exhaustive evidence inlining in the human body;
- expansion beyond acquired code;
- proof that an agent consumed or understood the artifact;
- organization-wide effectiveness claims from the dogfood cases.

## Design consequences

This design adds structured state and validation rather than stronger prose alone.
Implementations must extend the bundle, renderer, package schema, validator, public
skills, profiles, context schema, examples, and tests together. Partial rollout would
recreate the silent-omission failure: a candidate model without rendering loses
evidence, while rendering without inventory cannot prove coverage.

The main unresolved host concern is capability discovery. GitHub-hosted references can
be preserved when resolvable, but local-only media must degrade until the host exposes
an approved upload or attachment action. This design intentionally records that limit
instead of inventing a portable media path.
