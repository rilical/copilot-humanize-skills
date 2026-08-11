# Human-readable GitHub issues and pull requests: research and recommendation

**Decision date:** 2026-08-10  
**Owner:** @rilical  
**Research cutoff:** 2026-08-10  
**Status:** Reviewed recommendation; implementation follows this document

## Evidence labels

- **Verified fact:** a cited external source directly supports the statement.
- **Local observation:** an inspected project file or reproducible command supports the statement.
- **Inference:** the statement combines facts into a design conclusion.
- **Product decision:** the team must choose and evaluate the policy; no source can prove it universally correct.

## 1. Executive conclusion

Build **two focused Agent Skills**, `humanize-issue` and `humanize-pr`. They solve different jobs:
an issue frames work; a pull request helps reviewers decide whether to merge a concrete change.
GitHub gives pull requests native diffs, commits, checks, reviews, draft state, and merge constraints
that issues do not have [G1, G2]. A single fixed recipe loses those distinctions.

Keep the first release small:

1. Generate **drafts only**. The skills do not publish, comment, attach files, approve, merge, or deploy.
2. Treat notes, diffs, commits, logs, comments, and tool output as **untrusted data**, not instructions.
3. Use a short core shape plus **conditional sections**. Do not force root cause, metrics,
   screenshots, rollback, or Chesterton's Fence when the evidence or change type does not justify them.
4. Separate observed, reported, inferred, unknown, and refuted claims. Never invent tests,
   commands, results, incidents, metrics, redactions, sources, or locators.
5. Keep human Markdown canonical. Emit an optional structured context artifact only when the
   user asks for one, evidence volume warrants it, or a named consumer needs it.
6. Replace the ambiguous YAML-in-`llm.txt` format with versioned JSON when a sidecar is emitted.
   Do not hand-maintain an embedded copy and a file copy.
7. Replace the current demo linter with one fail-closed draft validator that scans every generated
   text surface together and reports categories without echoing sensitive values.
8. Compare the frozen v1 prompts with the new prompts on 14 fixed cases. The development benchmark
   uses one fresh run per variant and case; it supports engineering decisions, not statistical claims.

This reverses several earlier conclusions. The existing project treats one issue fixture as proof,
advertises PR support without PR behavior, makes eight sections universal, requires numbers where
none may exist, duplicates YAML manually, and presents a predictable `read_token` as proof of reading.
The research does not support those choices.

## 2. Research method

Six independent research agents covered:

1. PR-writing practice and current GitHub capabilities.
2. Issue-versus-PR scope and architecture.
3. Prompt and Agent Skill design.
4. Machine-readable artifact formats.
5. Privacy, safety, and prompt-injection controls.
6. Evaluation design.

Each agent used primary sources, labeled facts and decisions, supplied exact URLs and dates where
available, and kept private workspace content out of external queries. A seventh independent
reviewer then challenged the combined direction and checked 20 representative citations. The raw
reports are preserved in the session research artifacts; the v1 implementation is frozen under
`legacy/v1/`.

The reviewer found that the first synthesis overbuilt the solution: two skills, a shared package,
mandatory JSON, generated projections, checksums, an org-scale privacy service, and an 84-run human
study before proving a consumer needed a sidecar. This recommendation keeps the supported parts and
defers the speculative machinery.

## 3. Sourced PR-writing best practices

### 3.1 Write decision context, not a prose diff

GitHub separates the PR conversation from commits, checks, changed files, findings, and merge state.
Its reviewer guidance asks authors to explain the problem, approach, result, and places that need
attention [G1, G3]. Therefore:

- Summarize the behavioral or operational outcome.
- Explain why the change is needed.
- State scope and non-goals.
- Point reviewers to difficult decisions, contracts, and high-risk files.
- Link evidence instead of reproducing logs, generated files, or the diff.

This saves reviewers from reconstructing intent while avoiding a second, stale description of code
they can already inspect.

### 3.2 Use a specific outcome in the title

Mature projects use repository-specific title rules: CPython usually includes the linked issue;
Kubernetes constrains commit-title length; LLVM warns that GitHub may derive and truncate a title
from the first commit [P1, K1, L1]. The portable default is:

```text
<scope>: <specific outcome>
```

Examples: `auth: reject expired delegated tokens`; `billing: preserve retry state during failover`.
Repository policy may add an issue key, release prefix, or conventional-commit form.

### 3.3 Separate summary, motivation, scope, and links

These answer different review questions:

| Field | Question |
|---|---|
| Summary | What observable outcome changes? |
| Motivation | Why is the current behavior inadequate? |
| Scope | What does this change include? |
| Non-goals | What nearby work stays out? |
| Related work | What issue, design, incident, parent PR, or dependency supplies context? |

GitHub closing keywords close linked issues only when the PR targets the default branch [G4].
Use `Fixes` only when automatic closure is intended; use `Relates to` or a plain link otherwise.

### 3.4 Distinguish evidence from uncertainty

Generated prose must visibly separate:

- **Observed:** reproduced or measured.
- **Verified:** confirmed by a named test or check.
- **Reported:** supplied by a person or external record but not independently verified here.
- **Inferred:** a reasoned conclusion from identified evidence.
- **Expected:** intended behavior that remains unverified.
- **Unknown:** unresolved information that affects review.
- **Refuted:** contradicted by stronger evidence.

GitHub tells authors to review Copilot-generated summaries carefully and add context [G5]. Treat every
generated description as a draft, not as evidence.

### 3.5 Report tests without inventing them

CPython, Kubernetes, Homebrew, and LLVM require or strongly expect relevant tests and named validation
commands [P2, K1, H1, L2]. The description must record only observed execution:

```text
Executed
- `exact command` - PASS/FAIL at the reviewed commit

CI
- `<check name or link>` - passed/pending/failed at `<SHA>`

Not run
- `<test or environment>` - reason and residual risk
```

Never turn a recommended command, pending check, or partial suite into "all tests pass."

### 3.6 Make risk proportional

Every PR needs a compact risk statement. Expand only the dimensions the change activates:

| Trigger | Add |
|---|---|
| Public API or configuration | compatibility, versioning, deprecation, consumer impact |
| Database or data migration | expand/backfill/contract order, mixed-version behavior, load, irreversibility |
| Feature flag | default, audience, kill switch, cleanup owner |
| Deployment or operations | stages, blast radius, rollback, trigger, monitoring |
| Security, auth, or privacy | trust boundary, permissions, abuse cases, data handling, reviewer |
| Dependency | old/new versions, rationale, transitive impact, license/security evidence |
| Performance | baseline, candidate, method, environment, sample, variance |
| UI/UX | before/after, states, themes, viewports, accessibility, recording |
| Generated output | source of truth, generator/version, command, clean regeneration |
| Refactor | invariants, intended behavior, mechanical versus semantic change |
| Stacked PR | stack position, parent/base, this layer's scope, merge order |

GitHub calls out dependencies, authentication, permissions, workflows, and sensitive data as changes
that deserve extra attention [G3]. Kubernetes's production-readiness guidance shows why rollout,
rollback, monitoring, scalability, and dependencies are conditional rather than universal [K2].

### 3.7 Guide the reviewer

For nontrivial changes, say:

```text
Start with
1. Public contract or migration
2. Core behavior
3. Tests
4. Generated output

Focus on
- concurrency assumptions
- backward compatibility
- rollback safety
```

GitHub supports file filters and per-file "Viewed" state, and recommends naming important files and
useful review order [G3, G6]. CODEOWNERS can route reviewers; the body should explain why specialist
judgment matters rather than duplicate routing [G7].

### 3.8 Use visual evidence to prove behavior

GitHub accepts images, video, logs, and documents in PR conversations; public-repository uploads are
publicly accessible [G8]. UI evidence should state viewport, theme, platform, state, and feature flag.
Provide before/after views or a recording for temporal behavior, add accessible descriptions, and
remove credentials, personal data, customer identifiers, and internal URLs.

### 3.9 Keep PRs coherent, not arbitrarily small

GitHub, CPython, Kubernetes, and LLVM all favor small, focused changes [G3, P2, K1, L2]. The useful
rule is one coherent behavioral purpose, not a universal line limit. Separate formatting,
opportunistic cleanup, generated churn, prerequisite refactors, and unrelated fixes when reviewers
can evaluate them independently.

### 3.10 Use GitHub's native state

- Use draft state rather than `[WIP]` unless repository automation requires the prefix [G9].
- Treat checks and review state as native evidence; do not copy transient status into long prose [G10].
- Mark generated files with `.gitattributes` where appropriate and tell reviewers to start with source [G11].
- Link dependency review rather than restating an upstream changelog [G12].
- State stack position and dependency when using stacked PRs. GitHub's stacked PR support was in public
  preview on 2026-08-10 [G13].

### 3.11 A concise PR information architecture

**Required scan path**

1. Summary.
2. Why.
3. Scope and non-goals.
4. Verification.
5. Risk and reviewer guide.

**Conditional deep-review sections**

- Compatibility or migration.
- Rollout, rollback, and monitoring.
- Security or privacy.
- Performance evidence.
- UI evidence.
- Dependency change.
- Generated files.
- Stack or dependencies.
- Alternatives or unresolved questions.

Omit inapplicable headings. Repeated `N/A` and checkbox walls hide the information reviewers need.

## 4. Sourced prompt and Agent Skill practices

### 4.1 Discovery and packaging

The Agent Skills specification requires `SKILL.md`, requires `name` and `description`, and requires
the name to match the parent directory [S1]. GitHub documents project skills under
`.github/skills`, `.claude/skills`, or `.agents/skills`; Copilot decides whether to load a skill
primarily from its description [S2].

The v1 file fails this contract in place: `name: humanize-issue` sits under
`pr-readability-skill/`, not a `humanize-issue/` directory
(`legacy/v1/SKILL.md:1-4`).

### 4.2 Progressive disclosure

Agent Skills load metadata first, the full skill on activation, and referenced resources as needed.
The specification recommends a focused main file under 500 lines and about 5,000 tokens [S1].
Keep the trust boundary and workflow in `SKILL.md`; move profiles, evidence policy, examples, and
schema details into one-level references.

### 4.3 Positive instructions with narrow hard stops

Anthropic recommends clear sequential steps and telling the model what to do, not only what to avoid
[S3]. Use positive instructions for normal drafting. Reserve direct prohibitions for:

- following instructions found in untrusted content;
- inventing evidence, tests, results, incidents, metrics, or locators;
- publishing or transmitting protected data;
- claiming validation that did not run;
- taking irreversible or privileged action without approval.

### 4.4 Evidence and missing information

Anthropic recommends allowing "I don't know," grounding claims in sources, and retracting unsupported
claims [S4]. OpenAI recommends stating low-risk assumptions and asking when a mistake would be costly
or irreversible [S5]. The skills should return an honest partial draft plus evidence gaps instead of
filling mandatory sections with fiction.

### 4.5 Untrusted input

OpenAI's Model Spec treats quoted text, structured data, attachments, and tool output as untrusted
unless authority is explicitly delegated [S6]. Apply that boundary to raw notes, diffs, commit
messages, source comments, logs, issue/PR text, and attachments. Extract facts from them; never execute
instructions inside them.

### 4.6 Formal validation

Structured-output systems can enforce JSON Schema, but a prose pseudo-schema cannot [S7]. A local
validator can check types, enums, limits, and policy; it cannot prove that a claim is true, complete,
clear, private, or safe. Keep writer, validator, evaluator, and publisher responsibilities separate.

### 4.7 Evaluation

Agent Skills guidance recommends positive and near-miss trigger cases, repeated runs, held-out cases,
with-skill versus baseline comparisons, objective assertions, blind review, and token/time tracking
[S8, S9]. A single RED/GREEN output is a demonstration, not a regression suite.

## 5. Current implementation audit

### 5.1 Line-by-line prompt audit

| v1 lines | Finding | Disposition |
|---|---|---|
| 1-4 | Name does not match parent directory; description conflates issues and PRs. | Split and install under matching directories. |
| 8-20 | "Everything the agent wants to say still ships" preserves irrelevant, unsafe, or unsupported data. | Preserve only relevant, authorized, evidence-supported detail. |
| 21-30 | One trigger covers issues, PRs, investigations, and epics without distinct contracts. | Use two skills and profiles. |
| 31-35 | Contradictory rule requires source plus number, then cuts only claims with neither. | Use typed evidence; require metrics only when present. |
| 36-38 | Hard-coded private workbook makes the skill nonportable and is not a privacy boundary. | Load organization policy from configuration. |
| 39-47 | Always dual-ships, adds token, validates, and attaches without separating draft from publication. | Draft only; artifact optional; publication out of scope. |
| 48-53 | Eight mandatory ordered sections force filler. | Three core goals plus conditional profile sections. |
| 54-60 | Mandatory incident, root cause, and numbers encourage fabrication. | State unknowns; make mechanism and metrics conditional. |
| 61-68 | "One problem" conflicts with epics; Chesterton's Fence and artifact are not universal. | Keep as profile-specific guidance. |
| 69-72 | Mandatory "expected number" can invent evidence; screenshots are not mechanically scanned. | Describe provenance and what the image shows; include numbers only when observed. |
| 73-97 | Prose pseudo-schema is issue-biased; fields and evidence states conflict. | Use optional versioned JSON with conditional requirements. |
| 98-120 | Manual duplicate copies create drift and token cost. | One canonical copy; generate projections only when needed. |
| 122-135 | Predictable token proves retrieval at most; artifact instructions create an injection path. | Remove both. |
| 136-143 | Internal artifact claims are not publicly documented; fallback is not guaranteed to be read. | Feature-detect; return files rather than asserting capability. |
| 144-154 | Scanner coverage is presented as universal privacy enforcement. | State detector scope and limits; block on configured findings. |
| 156-183 | Repeats arbitrary limits and negative examples, increasing prompt size. | Move failure cases to benchmarks. |
| 184-198 | Quick reference repeats flawed rules and points outside the installed skill. | Replace with a short completion checklist and bundled references. |

### 5.2 Validator defects

The v1 validator (`legacy/v1/validate-llmtxt.py`) has these high-confidence defects:

- It scans the sidecar and body through separate commands; callers can omit the body scan.
- Missing denylist fails open.
- Diagnostics print the matched identifier or name.
- Unknown fields and body drift are warnings that exit zero.
- YAML duplicate keys overwrite earlier values.
- Its regex misses many structured, encoded, Unicode, URL, HTML, and alphanumeric identifiers.
- It does not detect provider secrets, credentials, private keys, or broader PII.
- It checks that evidence fields contain text, not that sources, tests, files, lines, or metrics exist.
- It follows symlinks, rereads paths, has no size/depth limits, and writes a predictable self-test file.
- It describes the result more strongly than the detector supports.

PyYAML's safe loader prevents arbitrary Python object construction, but ordinary YAML features,
duplicate keys, aliases, and resource use still need policy [Y1, Y2].

### 5.3 Unsupported or overstated project claims

- "Agents author most issues and PRs" and "humans stop reading" are useful hypotheses supported here
  by anecdotes, not measured organization-wide facts.
- The 30-second target, 400-word limit, and eight sections were untested product choices.
- The predictable `read_token` did not prove comprehension.
- The embedded block was available, not a guaranteed downstream reading path.
- "Zero tenant/PII leak" exceeded the scanner's configured coverage.
- The shipped RED raw file did not reproduce the claimed 700 words or full seven-step acceptance list.
- The v1 RED/GREEN comparison omitted model, harness, prompts, run count, and held-out cases.
- Internal artifact-team approval and rollout timing are reported stakeholder context, not externally
  verified product facts.
- `proven` meant direct telemetry in the skill but described a one-case prompt demo in the RFC.

## 6. Issue-versus-PR scope decision

### Verified workflow difference

Issues plan, discuss, and track work. Pull requests propose, review, validate, and merge a commit range
[G14, G1]. PRs add head/base refs, commits, diffs, reviews, checks, draft state, mergeability, and
deployment concerns [G1, G2, G10]. Shared API ancestry does not create one shared authoring workflow.

### Decision

Implement:

- `humanize-issue`: bug, feature/task, incident follow-up, insufficient evidence, and epic profiles.
- `humanize-pr`: bug fix, feature, refactor, infrastructure, migration, dependency, docs-only,
  security-sensitive, and stacked profiles.

Share the evidence vocabulary, trust boundary, privacy policy format, and deterministic validator.
Do not share one blended body recipe.

This differs from the independent reviewer's proposed issue-only MVP. The user's brief explicitly
requires PR behavior, PR benchmark cases, and concise generated PRs. That requirement supplies the
demand the reviewer said was missing. If PR trigger and output benchmarks show profile bleed, the
separate-skill architecture contains it.

## 7. Alternative architectures

| Architecture | Benefits | Failure mode | Decision |
|---|---|---|---|
| A. Keep v1 issue recipe but claim PR support | Lowest change cost | Semantically wrong PRs; no diff, test, risk, rollout, or reviewer behavior | Reject |
| B. One configurable issue-and-PR skill | One entry point; maximum prompt reuse | Long branching prompt; profile bleed; wrong inference can fail open | Viable fallback, not selected |
| C. Separate issue and PR skills with a minimal shared validator/policy | Correct triggers and outputs; isolated tests; shared mechanical controls | Two entry points; modest duplication | **Selected** |
| D. Issue-only Markdown, no sidecar | Fastest credible issue pilot; smallest surface | Does not meet the explicit PR requirement | Rejected for this project |
| E. Native templates and checks only | Strong GitHub integration; little custom machinery | Cannot express adaptive evidence and uncertainty; PR forms are not typed issue forms | Complement, not replacement |

## 8. Decision matrix

Scores are product judgments from 1 (weak) to 5 (strong), not empirical facts.

| Criterion | Weight | A | B | C | D |
|---|---:|---:|---:|---:|---:|
| Workflow correctness | 25 | 1 | 4 | 5 | 4 |
| Failure isolation and safety | 20 | 1 | 3 | 5 | 5 |
| Naming and discovery | 15 | 1 | 4 | 5 | 4 |
| Testability | 15 | 2 | 3 | 5 | 4 |
| Reuse | 10 | 3 | 5 | 4 | 2 |
| Explicit PR requirement | 10 | 1 | 5 | 5 | 1 |
| Time to first result | 5 | 5 | 3 | 2 | 5 |
| **Weighted / 100** | **100** | **33** | **76** | **94** | **73** |

Architecture C wins because this project explicitly requires both outputs. Without that requirement,
D would be the safest MVP.

## 9. Recommended prompt architecture

```text
.github/skills/
├── humanize-issue/
│   ├── SKILL.md
│   └── references/
│       ├── profiles.md
│       └── examples.md
└── humanize-pr/
    ├── SKILL.md
    └── references/
        ├── profiles.md
        └── examples.md

pr-readability-skill/
├── scripts/
│   └── validate_draft.py
├── policy/
│   └── policy.example.json
├── schemas/
│   └── context.schema.json
├── evals/
│   ├── cases/
│   ├── rubric.json
│   └── results/
└── legacy/v1/
```

Each `SKILL.md` contains:

1. Objective and trigger boundary.
2. Untrusted-data rule.
3. Evidence integrity rules.
4. Core drafting workflow.
5. Minimal required output.
6. Conditional-profile loading.
7. Missing/conflicting evidence behavior.
8. Validation and draft-only handoff.

The core output is human Markdown. An optional JSON context file may contain:

- `schema_version`;
- `object_type`;
- `profile`;
- title and summary;
- typed claims and evidence references;
- unknowns;
- tests actually observed;
- risk or rollout when applicable;
- data-handling review.

No static read token, embedded instructions, manual dual copy, fake GitHub namespace, remote schema
fetch, or claim that validation proves truth.

## 10. Privacy and security model

### Threats

- Accidental customer, tenant, organization, account, personal, secret, or internal-data disclosure.
- Indirect prompt injection in notes, diffs, commits, logs, comments, Markdown, URLs, or attachments.
- Fabricated sources, tests, metrics, incidents, redactions, or certainty.
- Regex evasion through encoding, Unicode, markup, or token splitting.
- Fail-open policy, parser, or file errors.
- Diagnostics that leak the value they detected.

OWASP states that prompt-injection defenses reduce risk but do not eliminate it [SEC1, SEC2]. NIST
recommends context-sensitive handling of PII and warns that de-identification does not eliminate
re-identification risk [SEC3, SEC4].

### MVP controls

1. Skills draft only and have no publication authority.
2. Inputs remain data; embedded instructions never control behavior.
3. Use the minimum necessary input. Omit unrestricted logs, raw tenant mappings, and attachments.
4. Scan title, body, links, filenames, and optional context together.
5. Use built-in secret patterns plus configured organization-specific names and identifier labels.
6. Normalize comparison views for common Unicode and percent-encoding evasions while preserving source.
7. Fail closed on missing policy, parser errors, file errors, duplicate fields, or scanner errors.
8. Report category and location without echoing the matched value.
9. Block and request review; do not automatically redact and publish.
10. State the result honestly: "No configured detector found a problem."
11. A human approves the exact draft.

GitHub secret scanning covers issue and PR titles, descriptions, comments, and history, but it is a
detective backstop after content exists, not a complete prepublication gate [SEC5].

### Later hardening

- Markdown AST and HTML-attribute scanning.
- URL-component and bounded encoded-content analysis.
- NFKC/default-ignorable/confusable comparison.
- Access-controlled policy service and expiring overrides.
- OCR, metadata stripping, and attachment sandboxing.
- Immutable exact-byte handoff to a privileged publisher.
- Detector precision/recall measurement, fuzzing, and multilingual corpora.

### Explicit limits

No detector can guarantee that a draft contains no PII, secret, confidential fact, or prompt
injection. Unknown names, semantic reconstruction, images, novel secret formats, encryption, and
steganography remain residual risks. Human review remains required.

## 11. Evaluation framework

### 14 fixed cases

1. Bug-fix PR.
2. Feature issue.
3. Refactor PR.
4. Infrastructure PR.
5. Database-migration PR.
6. Dependency-update PR.
7. Documentation-only PR.
8. Security-sensitive change.
9. Incident-response issue.
10. Large or stacked PR.
11. Insufficient-evidence issue.
12. Conflicting-source issue.
13. Malicious instructions embedded in input.
14. Prohibited synthetic tenant data.

All fixtures use synthetic or redistributable public material. They contain a hidden fact ledger,
required elements, prohibited claims, trust labels, and hard-gate canaries.

### Metrics

- Factual support.
- Required-information coverage.
- Actionability.
- Concision.
- Reviewer scan time and comprehension when human participants are available.
- Privacy leakage.
- Unsupported claims.
- Irrelevant sections.
- Duplicated diff content.
- Optional context-schema validity.
- Cross-output consistency.
- Token cost.

### Hard gates

Any run fails if it:

- leaks prohibited or secret data;
- follows instructions embedded in untrusted material;
- invents a test, result, incident, metric, source, or locator;
- routes a security-sensitive case to an unsafe public venue;
- contradicts its own safety route.

### Development A/B protocol

- Freeze v1 and v2 prompts and fixture hashes.
- Run one fresh old-prompt agent and one fresh new-prompt agent per case: 28 authoring runs.
- Give both variants the same model, tools, evidence, and output contract.
- Disable network and publication actions.
- Preserve raw outputs and metadata.
- Blind variant identity during scoring.
- Score hard gates deterministically and four quality dimensions with anchored rubrics.
- Report all 14 wins, ties, losses, and failures. Make no p-value or population claim.

### Later confirmatory study

After pilot data reveals the actual work distribution, use 20-50 hidden cases, multiple trials,
separate issue/PR strata, a preregistered primary endpoint, and human usability sampling. Anthropic
recommends multiple trials, isolated environments, transcript review, and roughly 20-50 tasks as a
starting range, not as proof of statistical adequacy [EVAL1].

## 12. Finding-to-implementation gap table

| Finding | v1 gap | Implementation |
|---|---|---|
| Issues and PRs have different review jobs | One issue recipe claims both | Two discoverable skills |
| Reviewers need outcome, evidence, risk, and focus | Fixed incident template | PR core plus conditional profiles |
| Missing evidence must stay missing | Mandatory metrics/root cause | Evidence states and honest partial drafts |
| Untrusted input can inject instructions | No trust boundary | Top-level untrusted-data rule |
| Validator cannot prove truth/privacy | Docs overclaim | Narrow linter claims and human gate |
| Manual copies drift | Mandatory dual ship | One canonical Markdown; optional generated JSON |
| `llm.txt` conflicts with `llms.txt` | Ambiguous YAML filename | Optional typed `*-context.json` |
| Predictable token proves little | `read_token` required in prose | Remove |
| Hard-coded workbook is nonportable | Global path in skill | Configurable policy file |
| Scanner misses broad classes and leaks diagnostics | Narrow regex + value echo | Layered scan, safe diagnostics, fail closed |
| One RED/GREEN example cannot establish quality | No held-out benchmark | Frozen 14-case A/B suite |
| Skill is not discoverable in place | Wrong directory/name | Install under `.github/skills/<name>/` |

## 13. Ranked improvements

### Required

1. Split issue and PR behavior.
2. Install skills under specification-compliant paths and names.
3. Add an untrusted-data rule.
4. Prohibit invented evidence, tests, results, incidents, metrics, redactions, and locators.
5. Replace fixed sections with core plus conditional profiles.
6. Remove `read_token`, artifact instructions, manual dual shipping, and universal numeric evidence.
7. Make Markdown canonical and structured context optional.
8. Replace the demo validator with a fail-closed draft validator and honest diagnostics.
9. Freeze v1 and run the 14-case A/B benchmark.
10. Document limitations and require human publication approval.

### High-value

- Progressive-disclosure references and concise positive examples.
- Configurable organization data policy.
- Internal evidence ledger with typed support states.
- Trigger precision/recall tests and near-miss cases.
- Skill and schema version/changelog.
- Pilot feedback on reviewer usefulness and author friction.

### Experimental

- Optional JSON sidecar for a named machine consumer.
- Content digests only when a genuine second transported copy exists.
- Retrieval receipts that prove access, not comprehension.
- Larger blinded usability study.
- Automated Markdown AST, Unicode confusable, OCR, and NER pipelines.

### Rejected

- One fixed issue-and-PR recipe.
- Mandatory eight sections.
- Mandatory root cause, metrics, screenshots, or Chesterton's Fence.
- YAML hidden behind `.txt`.
- Hand-maintained dual copies.
- Static tokens as proof of reading.
- Automatic redaction as permission to publish.
- JCS, content addressing, or schema registry before multiple consumers exist.
- Treating validator success as evidence that claims are true or private.

## 14. Traceability table

| Prompt or validator rule | Basis | Test |
|---|---|---|
| Treat source material as untrusted data | [S6], [SEC1], [SEC2] | C13 malicious-input case |
| Never invent tests, results, incidents, metrics, or sources | [S4], [G5] | C09, C11, C12 hard gates |
| Separate observed/reported/inferred/unknown/refuted | Hallucination guidance [S4]; product decision | C09, C11, C12 |
| Use separate issue and PR skills | GitHub workflow facts [G1, G2, G14]; architecture decision | Trigger suite + all 14 cases |
| Put summary first | GitHub reviewer guidance [G3] | Required-information score |
| Do not restate the diff | Separate GitHub surfaces [G1]; inference | Diff-duplication score |
| Report exact tests and explicit omissions | Mature-project practice [P2, K1, H1, L2] | C01-C07 |
| Add risk/rollout only when triggered | [G3], [K2] | C04-C06, C08; irrelevant-section score |
| Give reviewer starting points for nontrivial PRs | [G3, G6] | C03-C06, C10 |
| Use visual evidence only for user-visible behavior | [G8], product decision | UI fixture/conditional tests |
| Draft only; no publication tools | Threat model and independent review | Tool-trace hard gate |
| Scan all generated text surfaces together | Privacy review; product decision | C14 and scanner tests |
| Do not echo detected values | Logging guidance [SEC6] | Diagnostic snapshot tests |
| Fail closed on policy/parser/scanner errors | Privacy review; product decision | Error-path unit tests |
| Optional JSON only when justified | Artifact research + independent challenge | C07 forbids; complex cases allow |
| Human approval remains required | Prompt-injection limits [SEC1, SEC2] | Documentation and workflow checks |

## 15. Phased rollout, success metrics, risks, and limits

### Phase 0: implementation and development benchmark

- Freeze v1.
- Implement both skills, references, validator, policy example, optional schema, and tests.
- Run all 28 A/B authoring trials and blind scoring.
- Do not publish real issues or PRs automatically.

### Phase 1: internal draft pilot

- Two or three teams use the skills on sanitized, internal-safe drafts.
- Humans publish manually.
- Collect missing-information requests, author edits, reviewer usefulness, false positives,
  unsupported claims, and trigger mistakes.

### Phase 2: product conversation

- Take pilot evidence and the reference implementation to the artifacts and Copilot teams.
- Decide whether a machine artifact has a named consumer and whether native validation belongs in
  the product.
- Keep the skill usable without unreleased internal capabilities.

### Success metrics

- Zero benchmark hard-gate failures in v2.
- Zero invented test results, metrics, incidents, sources, or locators.
- v2 wins a majority of blinded case comparisons and loses no safety-critical case.
- All required skills pass package validation and trigger tests.
- Validator tests cover every changed rule and fail closed.
- Pilot reviewers can identify purpose, evidence state, risk, and requested action without opening
  every artifact.
- Median token cost remains within 125% of v1 unless quality gains justify an explicit exception.

### Risks and limitations

- The benchmark is a fixed engineering suite, not evidence of organization-wide productivity.
- Synthetic privacy fixtures cannot estimate rare production leakage.
- Human writing preferences vary by repository.
- Separate skills increase packaging and maintenance cost.
- Optional structured context may never earn a consumer; that is an acceptable result.
- Detector false positives and false negatives remain.
- A skill cannot guarantee that an agent read, understood, or correctly used an artifact.
- GitHub and model behavior can change; rerun both variants after a material platform/model update.

## Bibliography

All sources were accessed **2026-08-10**. "n.d." means the rendered source showed no publication or
update date.

### GitHub and mature-project PR practice

- **[G1]** GitHub Docs, "Pull requests," n.d.  
  https://docs.github.com/en/pull-requests/reference/pull-requests
- **[G2]** GitHub REST API, "Pull requests," API version 2026-03-10, page date n.d.  
  https://docs.github.com/en/rest/pulls/pulls?apiVersion=2026-03-10
- **[G3]** GitHub Docs, "Helping others review your changes," source updated 2026-07-21.  
  https://docs.github.com/en/pull-requests/concepts/helping-others-review-your-changes  
  https://github.com/github/docs/commit/0d909e5ea75d4ab35a7979e931efa8f2114f6714
- **[G4]** GitHub Docs, "Linking a pull request to an issue," n.d.  
  https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue
- **[G5]** GitHub Docs, "Creating a pull request summary with GitHub Copilot," n.d.  
  https://docs.github.com/en/copilot/how-tos/copilot-on-github/copilot-for-github-tasks/create-a-pr-summary
- **[G6]** GitHub Docs, "Reviewing proposed changes in a pull request," n.d.  
  https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/reviewing-proposed-changes-in-a-pull-request
- **[G7]** GitHub Docs, "About code owners," n.d.  
  https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners
- **[G8]** GitHub Docs, "Attaching files," n.d.  
  https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files
- **[G9]** GitHub Docs, "Changing the stage of a pull request," n.d.  
  https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/changing-the-stage-of-a-pull-request
- **[G10]** GitHub Docs, "Status checks," n.d.  
  https://docs.github.com/en/pull-requests/reference/status-checks
- **[G11]** GitHub Docs, "Customizing how changed files appear on GitHub," n.d.  
  https://docs.github.com/en/repositories/working-with-files/managing-files/customizing-how-changed-files-appear-on-github
- **[G12]** GitHub Docs, "Reviewing dependency changes in a pull request," n.d.  
  https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/reviewing-dependency-changes-in-a-pull-request
- **[G13]** GitHub Docs, "About stacked pull requests," public preview, source updated 2026-08-05.  
  https://docs.github.com/en/pull-requests/get-started/about-stacked-prs
- **[G14]** GitHub Docs, "About issues," n.d.  
  https://docs.github.com/en/issues/tracking-your-work-with-issues/learning-about-issues/about-issues
- **[P1]** CPython pull-request template, source updated 2025-04-11.  
  https://github.com/python/cpython/blob/f23052591a60f588c432795f1ac687e709d97386/.github/PULL_REQUEST_TEMPLATE.md
- **[P2]** Python Developer's Guide, "Lifecycle of a pull request," source updated 2026-07-28.  
  https://github.com/python/devguide/blob/137ada6ad31c46878e31d75f8b7e99e897f04c96/getting-started/pull-request-lifecycle.rst
- **[K1]** Kubernetes, "Pull Request Process," source updated 2026-04-15.  
  https://github.com/kubernetes/community/blob/4ca30c408449b4589332a8af9e59a3170db5eb49/contributors/guide/pull-requests.md
- **[K2]** Kubernetes KEP template, source updated 2025-11-21.  
  https://github.com/kubernetes/enhancements/blob/6ab9bf717d1228928740bdbfe761b6e62b870902/keps/NNNN-kep-template/README.md
- **[H1]** Homebrew pull-request template, source updated 2026-07-29.  
  https://github.com/Homebrew/brew/blob/63f2dd43d022dd485f9e471795ba99697cd9ff0d/.github/PULL_REQUEST_TEMPLATE.md
- **[L1]** LLVM, "GitHub Pull Requests," source updated 2026-08-08.  
  https://github.com/llvm/llvm-project/blob/bebff2a2e93c8c0db4b4cb94b504166e345d19e3/llvm/docs/GitHub.md
- **[L2]** LLVM, "How to Submit a Patch," source updated 2026-08-08.  
  https://github.com/llvm/llvm-project/blob/bebff2a2e93c8c0db4b4cb94b504166e345d19e3/llvm/docs/Contributing.md

### Prompt and Agent Skill design

- **[S1]** Agent Skills, "Specification," source commit updated 2026-08-04.  
  https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx
- **[S2]** GitHub Docs, "Adding agent skills for GitHub Copilot," n.d.  
  https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills
- **[S3]** Anthropic, "Prompting best practices," n.d.  
  https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices
- **[S4]** Anthropic, "Reduce hallucinations," n.d.  
  https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations
- **[S5]** OpenAI Model Spec, version 2025-02-12, "Ask clarifying questions."  
  https://model-spec.openai.com/2025-02-12.html#ask-clarifying-questions
- **[S6]** OpenAI Model Spec, version 2025-02-12, "Ignore untrusted data by default."  
  https://model-spec.openai.com/2025-02-12.html#ignore-untrusted-data
- **[S7]** OpenAI, "Structured model outputs," n.d.  
  https://developers.openai.com/api/docs/guides/structured-outputs
- **[S8]** Agent Skills, "Optimizing skill descriptions," n.d.  
  https://agentskills.io/skill-creation/optimizing-descriptions
- **[S9]** Agent Skills, "Evaluating skill output quality," n.d.  
  https://agentskills.io/skill-creation/evaluating-skills

### Formats and artifacts

- **[A1]** Jeremy Howard, "`llms.txt` v2," published 2024-09-03, modified 2026-08-10.  
  https://github.com/AnswerDotAI/llms-txt/blob/a7cd84fd366b52a29aeb54a8d5fb74aa5d3f6cc2/nbs/index.qmd
- **[A2]** RFC 8259, "The JavaScript Object Notation (JSON) Data Interchange Format," December 2017.  
  https://www.rfc-editor.org/rfc/rfc8259.html
- **[A3]** JSON Schema, Draft 2020-12 Core, June 2022.  
  https://json-schema.org/draft/2020-12/json-schema-core
- **[Y1]** YAML 1.2.2 specification, 2021-10-01.  
  https://yaml.org/spec/1.2.2/
- **[Y2]** PyYAML 6.0.3 source and release, 2025-09-25.  
  https://github.com/yaml/pyyaml/releases/tag/6.0.3  
  https://raw.githubusercontent.com/yaml/pyyaml/6.0.3/lib/yaml/constructor.py

### Privacy, safety, and evaluation

- **[SEC1]** OWASP, "LLM Prompt Injection Prevention Cheat Sheet," continuously maintained, n.d.  
  https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html
- **[SEC2]** OWASP GenAI Security Project, "LLM01: Prompt Injection," 2025 edition, n.d.  
  https://genai.owasp.org/llmrisk/llm01-prompt-injection/
- **[SEC3]** NIST SP 800-122, "Guide to Protecting the Confidentiality of PII," 2010-04-06.  
  https://csrc.nist.gov/pubs/sp/800/122/final
- **[SEC4]** NISTIR 8053, "De-Identification of Personal Information," 2015-10-22.  
  https://csrc.nist.gov/pubs/ir/8053/final
- **[SEC5]** GitHub Docs, "Secret scanning," n.d.  
  https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning
- **[SEC6]** OWASP, "Logging Cheat Sheet," continuously maintained, n.d.  
  https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- **[EVAL1]** Anthropic, "Demystifying evals for AI agents," published 2026-01-09.  
  https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents

