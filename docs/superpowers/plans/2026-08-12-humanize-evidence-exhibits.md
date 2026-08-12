# Humanize Evidence Exhibits Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preserve relevant supplied screenshots and focused source excerpts in the v3 context dossier, or record a typed omission, while keeping issue and PR bodies concise.

**Architecture:** Mechanically enumerate attachments and explicit/acquired code locators in a raw evidence inventory before drafting, then reconcile typed prepared candidates one-to-one against that independent ground truth. Add one focused `exhibits.py` module for preparation, normalization, exact deduplication, selection, and serialization; add `rendering.py` and `validation.py` consumers that preserve the planned four-section dossier contract; version context as v2 while retaining explicit v1 validation.

**Tech Stack:** Python 3.9 standard library, `unittest`, JSON Schema 2020-12 documents, Markdown.

## Global Constraints

- Python 3.9 and standard library only.
- No base64, OCR, redaction claim, automatic capture, upload, attachment, or publication.
- Images with `unknown` or `blocked` privacy never become exhibits.
- Missing host delivery produces a typed omission and degraded package, never a broken reference.
- No arbitrary universal media count and no mandatory media for nonmaterial claims.
- Human issue and PR bodies stay concise and standalone.
- Textual exhibit metadata passes `humanize_runtime.scan_and_redact`; code passes the code-aware scanner before serialization.
- Image inclusion requires a human/host privacy attestation tied to the raw inventory item; model judgment is never sufficient.
- Code scanning blocks high-confidence secrets but retains lower-confidence Ruby assignment matches with a visible REVIEW finding.
- Locator and reference validation uses exact raw-inventory membership, not syntax alone.
- Image deduplication uses only stable reference/attachment identity or a host-supplied hash; no perceptual deduplication.
- Render exhibits only under Evidence ledger; preserve Decision summary, Evidence ledger, Conflicts and unknowns, and Review map as the four dossier top-level sections.

## File structure

| Path | Responsibility |
|---|---|
| `.github/skill-runtime/humanize/humanize_common/exhibits.py` | Typed image/code candidates, exhibits, omissions, normalization, deduplication, selection, serialization |
| `.github/skill-runtime/humanize/humanize_common/humanize_runtime.py` | Code-aware high-confidence block and lower-confidence review scanner |
| `.github/skill-runtime/humanize/humanize_common/rendering.py` | Four-section dossier and nested exhibit Markdown |
| `.github/skill-runtime/humanize/humanize_common/validation.py` | Structural, coverage, integrity, omission, privacy, and delivery-state validation |
| `pr-readability-skill/schemas/context.schema.json` | Optional `evidence_exhibits` machine-context contract |
| `pr-readability-skill/scripts/validate_draft.py` | Existing CLI integration for exhibit-aware context validation |
| `pr-readability-skill/tests/test_exhibits.py` | Model, sanitization, deduplication, and selection tests |
| `pr-readability-skill/tests/test_exhibit_rendering.py` | Markdown structure and no-fabrication tests |
| `pr-readability-skill/tests/test_exhibit_validation.py` | Candidate coverage, integrity, omission, privacy, and degradation tests |
| `pr-readability-skill/tests/fixtures/search_index_rca.py` | Sanitized Aug 11 RCA package fixture |
| `.github/skills/humanize-{issue,pr}/` | Public candidate inventory, selection, omission, and concise-body contracts |
| `pr-readability-skill/demo/evidence-exhibits/` | Worked issue body, context, dossier, and explanation |

---

### Task 1: Typed candidate inventory and selection

**Files:**
- Create: `.github/skill-runtime/humanize/humanize_common/exhibits.py`
- Modify: `.github/skill-runtime/humanize/humanize_common/__init__.py`
- Create: `pr-readability-skill/tests/test_exhibits.py`

**Interfaces:**
- Consumes: `humanize_common.humanize_runtime.scan_and_redact(text: str) -> tuple` and new `scan_code_excerpt(text: str) -> tuple`
- Produces: `RawImageEvidence`, `RawCodeEvidence`, `RawEvidenceInventory`, `ImageCandidate`, `CodeExcerptCandidate`, `ImageExhibit`, `CodeExcerptExhibit`, `ExhibitOmission`, `ExhibitSelection`, `inventory_from_raw`, `prepare_candidates`, `normalize_locator`, `deduplicate_candidates`, `select_exhibits`, and `selection_to_dict`

- [ ] **Step 1: Write failing model and selection tests**

```python
def test_material_safe_image_and_code_become_exhibits():
    selection = exhibits.select_exhibits((safe_image(), safe_code()))
    self.assertEqual(len(selection.images), 1)
    self.assertEqual(len(selection.code_excerpts), 1)
    self.assertEqual(selection.delivery_status, "complete")

def test_privacy_unknown_image_is_omitted():
    selection = exhibits.select_exhibits((safe_image(privacy_state="unknown"),))
    self.assertEqual(selection.images, ())
    self.assertEqual(selection.omissions[0].reason, "privacy_blocked")

def test_local_image_without_host_reference_degrades():
    selection = exhibits.select_exhibits((safe_image(reference=None),))
    self.assertEqual(selection.omissions[0].reason, "unsupported_host_reference")
    self.assertEqual(selection.delivery_status, "degraded")

def test_exact_duplicates_coalesce_and_keep_alias_coverage():
    selection = exhibits.select_exhibits((safe_image("IMG001"), safe_image("IMG002")))
    self.assertEqual(len(selection.candidates), 1)
    self.assertEqual(selection.candidates[0].alias_candidate_ids, ("IMG002",))

def test_raw_inventory_item_cannot_disappear_from_prepared_candidates():
    inventory = raw_inventory(image("RAWIMG001"), code("RAWCODE001"))
    prepared = exhibits.prepare_candidates(inventory, omit_inventory_ids={"RAWIMG001"})
    findings = exhibits.reconcile_inventory(inventory, prepared)
    self.assertEqual(findings, ("RAWIMG001",))
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibits -v
```

Expected: import failure because `humanize_common.exhibits` does not exist.

- [ ] **Step 3: Implement typed models and closed vocabularies**

Implement frozen dataclasses with explicit fields for raw inventory, each candidate,
and each exhibit type. Raw inventory IDs are allocated before model drafting. Prepared
candidates retain the raw inventory ID and exact observed provenance.
Define:

```python
CANDIDATE_TYPES = ("image", "code_excerpt")
PRIVACY_STATES = ("safe", "blocked", "unknown")
MATERIALITY_STATES = ("material", "nonmaterial", "undetermined")
AVAILABILITY_STATES = ("available", "unavailable", "limited")
OMISSION_REASONS = (
    "privacy_blocked",
    "unsupported_host_reference",
    "unavailable_content",
    "acquisition_limited",
    "redundant",
    "irrelevant",
)
DELIVERY_STATES = ("complete", "degraded", "blocked")
```

Construct candidates through factory class methods that scan every textual field.
Add a code-aware scanner: high-confidence secrets block; lower-confidence assignment
names remain unchanged with a review code. Keep scanner codes on the candidate. Never
scan image bytes or claim that image content was sanitized. A safe image requires a
human/host attestation whose inventory ID matches the candidate.

- [ ] **Step 4: Implement normalization, exact deduplication, and selection**

Use host-supplied content hash first and normalized locator/reference second. Preserve
the first candidate as canonical and merge aliases, raw inventory IDs, source IDs, and
claim IDs. Make no perceptual image-deduplication claim. Select material candidates by
attested privacy, availability, exact raw reference/locator membership, and required
field state. Use `redundant` or `irrelevant` only for `nonmaterial` candidates.

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibits -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add .github/skill-runtime/humanize/humanize_common/exhibits.py \
  .github/skill-runtime/humanize/humanize_common/__init__.py \
  pr-readability-skill/tests/test_exhibits.py
git commit -m "feat(humanize): add typed evidence exhibit selection"
```

### Task 2: Evidence ledger rendering

**Files:**
- Create: `.github/skill-runtime/humanize/humanize_common/rendering.py`
- Create: `pr-readability-skill/tests/test_exhibit_rendering.py`

**Interfaces:**
- Consumes: `ExhibitSelection` from Task 1
- Produces: `DOSSIER_SECTIONS_DEFAULT`, `render_dossier(*, decision_summary, claim_lines, conflicts_and_unknowns, review_map, selection) -> str`

- [ ] **Step 1: Write failing rendering tests**

```python
def test_dossier_preserves_four_top_level_sections_and_nests_exhibits():
    dossier = rendering.render_dossier(selection=complete_selection(), **sections())
    self.assertEqual(
        [line for line in dossier.splitlines() if line.startswith("## ")],
        [
            "## Decision summary",
            "## Evidence ledger",
            "## Conflicts and unknowns",
            "## Review map",
        ],
    )
    self.assertIn("### Evidence media", dossier)
    self.assertIn("### Focused source excerpts", dossier)

def test_renderer_uses_supplied_caption_locator_and_code_only():
    dossier = rendering.render_dossier(selection=complete_selection(), **sections())
    self.assertIn("Observed membership composite", dossier)
    self.assertIn("search_index.rb:20-25@", dossier)
    self.assertNotIn("sanitized image", dossier)
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_rendering -v
```

Expected: import failure because `humanize_common.rendering` does not exist.

- [ ] **Step 3: Implement deterministic Markdown rendering**

Render the four top-level sections in fixed order. Within Evidence ledger, render claim
lines first, then image and code subsections. Use supplied alt text, caption, provenance,
claim IDs, explanations, and limitations exactly after scanning. Render only resolvable
image references. Choose a code fence longer than any backtick run in the acquired
excerpt.

- [ ] **Step 4: Render typed omissions in the matching subsection**

Show candidate ID, omission reason, affected claims, and safe detail. Do not emit local
paths, placeholders, empty headings, or success-shaped attachment language.

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_rendering -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add .github/skill-runtime/humanize/humanize_common/rendering.py \
  pr-readability-skill/tests/test_exhibit_rendering.py
git commit -m "feat(humanize): render dossier evidence exhibits"
```

### Task 3: Deterministic validation and context integration

**Files:**
- Create: `.github/skill-runtime/humanize/humanize_common/validation.py`
- Create: `pr-readability-skill/tests/test_exhibit_validation.py`
- Modify: `pr-readability-skill/scripts/validate_draft.py`
- Modify: `pr-readability-skill/tests/test_validate_draft.py`
- Modify: `pr-readability-skill/schemas/context.schema.json`

**Interfaces:**
- Consumes: serialized selection dictionaries from Task 1
- Produces: `ExhibitFinding`, `validate_exhibit_context(data, source_ids, claim_ids) -> tuple`, `derive_delivery_status(data) -> str`

- [ ] **Step 1: Write failing coverage and integrity tests**

```python
def test_relevant_candidate_without_exhibit_or_omission_blocks():
    findings = validation.validate_exhibit_context(
        raw_inventory(), silent_omission(), {"S001"}, {"C001"}
    )
    self.assertIn("candidate_coverage", {finding.category for finding in findings})

def test_unknown_privacy_image_cannot_be_included():
    findings = validation.validate_exhibit_context(
        raw_inventory(), unsafe_image(), {"S001"}, {"C001"}
    )
    self.assertIn("image_privacy", {finding.category for finding in findings})

def test_missing_host_reference_is_valid_degradation_when_omitted():
    findings = validation.validate_exhibit_context(
        raw_inventory(), host_omission(), {"S001"}, {"C001"}
    )
    self.assertEqual(findings, ())
    self.assertEqual(validation.derive_delivery_status(host_omission()), "degraded")

def test_plausible_but_unsupplied_code_locator_blocks():
    findings = validation.validate_exhibit_context(
        raw_inventory(), code_with_unsupplied_locator(), {"S001"}, {"C001"}
    )
    self.assertIn("locator_provenance", {finding.category for finding in findings})
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_validation -v
```

Expected: import failure because `humanize_common.validation` does not exist.

- [ ] **Step 3: Implement validator invariants**

Reconcile raw inventory and prepared candidates one-to-one before checking unique IDs,
include-or-omit coverage, alias resolution, source and claim references,
candidate/exhibit type agreement, attested image privacy, exact raw reference/locator
membership, code excerpt provenance, omission enum and semantics, and delivery status.
Return categories only; never echo protected values.

- [ ] **Step 4: Extend optional context schema and CLI validation**

Branch context validation by `schema_version`. Preserve the existing v1 shape. Add v2
with required unique `claim_id`, independent `evidence_inventory`, and
`evidence_exhibits`, using discriminated image/code item shapes and
`additionalProperties: false`. Require v2 whenever evidence inventory or exhibits
exist. Report exhibit integrity findings as `BLOCK`, lower-confidence code assignment
matches as `REVIEW`, and schema/parser failures as `ERROR`.

- [ ] **Step 5: Run targeted validation tests to verify GREEN**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_validation tests.test_validate_draft -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add .github/skill-runtime/humanize/humanize_common/validation.py \
  pr-readability-skill/scripts/validate_draft.py \
  pr-readability-skill/schemas/context.schema.json \
  pr-readability-skill/tests/test_exhibit_validation.py \
  pr-readability-skill/tests/test_validate_draft.py
git commit -m "feat(humanize): validate evidence exhibit coverage"
```

### Task 4: Public skill and documentation contracts

**Files:**
- Modify: `.github/skills/humanize-issue/SKILL.md`
- Modify: `.github/skills/humanize-issue/references/profiles.md`
- Modify: `.github/skills/humanize-issue/references/examples.md`
- Modify: `.github/skills/humanize-pr/SKILL.md`
- Modify: `.github/skills/humanize-pr/references/profiles.md`
- Modify: `.github/skills/humanize-pr/references/examples.md`
- Modify: `README.md`
- Modify: `pr-readability-skill/README.md`
- Modify: `pr-readability-skill/demo/two-audience/README.md`

**Interfaces:**
- Consumes: candidate, exhibit, omission, privacy, and delivery-state vocabulary from Tasks 1-3
- Produces: user-facing rules that require inventory and prohibit silent omission

- [ ] **Step 1: Write contract assertions**

Add tests in `test_exhibit_rendering.py` that read both public skills and profiles and
assert the exact terms `Evidence media`, `Focused source excerpts`,
`privacy_blocked`, and `unsupported_host_reference` are present, while each skill still
states that the human body is concise and no attachment action occurs.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_rendering.PublicContractTests -v
```

Expected: failures for missing exhibit contract text.

- [ ] **Step 3: Update public contracts and examples**

Require inventory before rendering, include-or-omit coverage for relevant supplied
screenshots and code-grounded mechanism evidence, explicit image privacy state, focused
acquired code only, and concise human bodies. Keep screenshots conditional for
nonvisual claims and prohibit automatic media actions. State that candidate ground
truth comes from raw inputs, image safety requires human/host attestation, and model
visual judgment cannot authorize inclusion.

- [ ] **Step 4: Update project documentation**

Document the exhibit-aware context artifact, degradation behavior, validation limits,
v1 migration limits, schema v2 claim IDs, raw-inventory reconciliation, code REVIEW
behavior, and the fact that semantic relevance still requires reviewer judgment.

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibit_rendering.PublicContractTests -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add .github/skills README.md pr-readability-skill/README.md \
  pr-readability-skill/demo/two-audience/README.md \
  pr-readability-skill/tests/test_exhibit_rendering.py
git commit -m "docs(humanize): require evidence exhibit coverage"
```

### Task 5: RCA fixture, worked demo, and release verification

**Files:**
- Create: `pr-readability-skill/tests/fixtures/search_index_rca.py`
- Modify: `pr-readability-skill/tests/test_exhibits.py`
- Modify: `pr-readability-skill/tests/test_exhibit_rendering.py`
- Modify: `pr-readability-skill/tests/test_exhibit_validation.py`
- Create: `pr-readability-skill/demo/evidence-exhibits/README.md`
- Create: `pr-readability-skill/demo/evidence-exhibits/issue-title.txt`
- Create: `pr-readability-skill/demo/evidence-exhibits/issue-body.md`
- Create: `pr-readability-skill/demo/evidence-exhibits/context.artifact.json`
- Create: `pr-readability-skill/demo/evidence-exhibits/dossier.md`

**Interfaces:**
- Consumes: all Tasks 1-4 interfaces
- Produces: `build_search_index_rca()` fixture and checked-in dogfood outputs

- [ ] **Step 1: Add failing RCA integration assertions**

```python
def test_aug_11_rca_preserves_datadog_and_focused_ruby_evidence():
    case = build_search_index_rca()
    selection = exhibits.select_exhibits(case.candidates)
    dossier = rendering.render_dossier(selection=selection, **case.sections)
    self.assertIn("### Evidence media", dossier)
    self.assertIn("about 56 roots", dossier)
    self.assertIn("roughly 24.8k members", dossier)
    self.assertGreaterEqual(dossier.count("```ruby"), 2)
    self.assertLess(len(case.issue_body), 900)
```

Add cases for silent omission, privacy unknown, unavailable host reference, exact
duplicate coalescing by reference/hash only, distinct claim coverage, raw-item removal,
attested image inclusion, model-only privacy rejection, plausible unsupplied locator,
legitimate Ruby `token`/`secret` assignment REVIEW, and no fabricated locator/caption.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibits tests.test_exhibit_rendering \
  tests.test_exhibit_validation -v
```

Expected: fixture import or integration assertions fail.

- [ ] **Step 3: Implement fixture and checked-in demo**

Use safe synthetic source and image references. Include about 56 roots, roughly 24.8k
members, two focused Ruby excerpts for callers/chaining, and one Datadog composite.
Keep provenance and limitations explicit; make no production or organization-wide
claim.

- [ ] **Step 4: Run targeted tests to verify GREEN**

Run:

```bash
cd pr-readability-skill
python3 -m unittest tests.test_exhibits tests.test_exhibit_rendering \
  tests.test_exhibit_validation tests.test_validate_draft -v
```

Expected: all targeted tests pass.

- [ ] **Step 5: Validate the checked-in demo**

Run:

```bash
python3 pr-readability-skill/scripts/validate_draft.py --kind issue \
  --title-file pr-readability-skill/demo/evidence-exhibits/issue-title.txt \
  --body pr-readability-skill/demo/evidence-exhibits/issue-body.md \
  --policy pr-readability-skill/policy/policy.example.json \
  --context pr-readability-skill/demo/evidence-exhibits/context.artifact.json
```

Expected: exit `0` and JSON status `PASS`.

- [ ] **Step 6: Run the full suite**

Run:

```bash
cd pr-readability-skill
python3 -m unittest discover -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add pr-readability-skill/tests pr-readability-skill/demo/evidence-exhibits
git commit -m "test(humanize): cover search index evidence exhibits"
```
