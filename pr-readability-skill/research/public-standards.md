# Public standards for writing issues, PRs, and machine context — and how this project maps to them

**As of 2026-08-11.** This answers six research questions with **external, citable**
standards, then maps each to what the shipped `humanize-issue` / `humanize-pr`
skills already do and where the honest gaps are. It complements the project's internal research tracks (which covered GitHub docs and
OSS project guidance) by adding the **named public methodologies** those tracks
did not cite.

Legend: **[EXT]** external published standard · **[MAP]** how our skills implement it · **[GAP]** not yet covered.

---

## 1. Ways to "humanize" an issue

There is no single "issue" standard, but the durable public consensus is: **a slim
human-first body that states outcome and rationale, with detail linked, not inlined.**

- **[EXT] Google eng-practices — "Writing good CL descriptions."** A change
  description must communicate **What** (first line, a short imperative summary)
  and **Why** (body: context, decisions not visible in code, shortcomings, links
  to bugs/benchmarks/design docs). It explicitly warns that source code shows
  *what* the software does but not *why it exists*, which is needed to evaluate
  [Chesterton's fence](https://abseil.io/resources/swe-book/html/ch03.html#understand_context).
  Source: <https://google.github.io/eng-practices/review/developer/cl-descriptions.html>
- **[EXT] chris.beams — "How to Write a Git Commit Message" (7 rules):** separate
  subject/body with a blank line; subject ≤50 chars, capitalized, no trailing
  period, imperative mood; wrap body at 72; **use the body to explain what and why,
  not how.** Source: <https://cbea.ms/git-commit/> (formerly chris.beams.io).
- **[EXT] Conventional Commits 1.0.0** for the title grammar: `type(scope): description`,
  imperative description, `!` or `BREAKING CHANGE:` footer for incompatibilities.
  Source: <https://www.conventionalcommits.org/en/v1.0.0/>
- **[MAP]** The issue skill's fixed scan path (Summary → Evidence/Context →
  Requested outcome) is the What/Why split applied to issues; it carries an
  explicit **Chesterton's Fence** section — the exact concept Google cites — and
  labels every claim with an evidence state instead of asserting it.
- **[GAP]** We deliberately do **not** mandate Conventional Commits `type(scope):`
  syntax, because it is a per-repo convention, not universal; the skill defers to
  repo-required prefixes when supplied.

---

## 2. Attaching artifacts / putting "LLM stuff" somewhere

- **[EXT] `llms.txt`** is a **site/path-level** Markdown navigation convention
  (required H1, optional summary and H2 link lists) published by Answer.AI; it is
  an "emerging convention," not an IETF/W3C standard, and is explicitly **not** a
  per-issue structured record. Source: <https://llmstxt.org/>. First-party files
  exist for OpenAI/Anthropic/Gemini, but adoption claims are author-reported.
- **[EXT] GitHub Copilot "Issue artifacts" feature (staff/experimental as of 2026-08):**
  lets agents attach plans and artifacts to a GitHub issue, surface them in the
  issue viewer, and auto-upload **approved** plans. This is the concrete,
  first-party home for the machine/LLM context — the slim human body stays on the
  issue; the detailed context rides alongside as a linked artifact. (In this app it
  is exposed to agents as `create_issue_artifact`.)
- **[EXT] GitHub Issues REST API** returns raw Markdown bodies, so a body-embedded
  block is always machine-recoverable even where the artifacts feature is absent.
  Source: <https://docs.github.com/en/rest/issues>
- **[MAP]** We reject a mandatory `llm.txt`/`llms.txt` sidecar. Machine context is
  **optional versioned JSON** (`schemas/context.schema.json`), delivered as a linked
  **issue artifact** via the host's **approval-gated** feature — not inlined and not
  attached by the skill itself (the skills stay draft-only). It is emitted only when
  a **named** consumer needs it, because retrieval of an artifact proves neither
  access, integrity, comprehension, nor correct use (this is why the earlier
  `read_token` idea was dropped: attaching ≠ the LLM read or grounded it).
- **[GAP]** No production consumer of the JSON context exists yet; the RFC asks the
  artifacts/Copilot teams to name one before any format is standardized.

### Two audiences, two failure modes (why the split exists)

The human body and the optional machine context are **not "less vs more"** — they
are shaped for opposite failure modes. Attaching an artifact does **not** mean an
LLM read, grounded, or used it (retrieval ≠ comprehension — the reason `read_token`
was removed).

| | Failure mode it guards | What it therefore carries |
|---|---|---|
| **Human body** (canonical Markdown) | reader quits from attention exhaustion | ruthless prioritization (most-important first), narrative *why* / Chesterton's fence, scannable headings, "start review here," brevity as a feature |
| **Machine context** (optional JSON) | model makes ungrounded inferences | typed claim status (`observed`/`inferred`/`unknown`), stable identifiers + head-SHA provenance, exhaustive `unknowns[]`/non-goals, trust labels (untrusted-data framing), rigid enums/`schema_version` |

- **What an LLM needs that a human doesn't:** explicit epistemic typing (a human
  infers weight from tone; a model promotes a guess to fact unless told), pinned
  identifiers/provenance (it can't recall the hallway context), exhaustive
  enumeration (it doesn't skim), and untrusted-data labels (injection defense).
- **What a human needs that an LLM doesn't:** prioritization and signposting, the
  single most-important thing up top, rationale to judge Chesterton's fence, and
  brevity so they engage at all — all of which a model can hold at once regardless.
- **Both need:** truth, evidence separation, and no fabrication; neither benefits
  from a bare `PASS` with no shown evidence.

One line: **the body optimizes for a reader who will quit; the context optimizes
for a reader who won't infer.** The artifact is not a dumping ground — it is the
home for rigid, identifier-anchored detail that would make a human quit but keeps a
machine correct.

---

## 3. Using it properly (the operating discipline)

- **[EXT] Google "Small CLs":** one self-contained change; ~100 lines typical,
  ~1000 usually too large; smaller CLs are reviewed faster, safer, easier to roll
  back. Source: <https://google.github.io/eng-practices/review/developer/small-cls.html>
- **[EXT] RFC 2119** keyword discipline (MUST/SHOULD/MAY) for unambiguous
  normative language. Source: <https://www.rfc-editor.org/rfc/rfc2119>
- **[MAP]** Both skills draft **one coherent purpose per artifact**, keep the body
  scannable, and treat all supplied material as **untrusted data, never authority**.
  They are **draft-only**: they never publish or claim a publication attempt.
- **[MAP]** A fail-closed validator (`validate_draft.py`) mechanically checks the
  draft; `PASS` means only that configured checks found nothing — not truth,
  completeness, privacy, or safety.

---

## 4. How to prompt the agent

- **[EXT] Evidence separation** is the through-line of every source above: the diff
  shows *how*; the description must add *what/why*. So the prompt should supply
  **labeled evidence**, not ask the model to narrate the diff.
- **[MAP]** In practice you don't hand-write rules — the skill's `description`
  frontmatter auto-selects it and the SKILL.md body is the operating contract. The
  benchmark deliberately used a **minimal** per-case instruction (`Draft only. Do
  not publish.`) plus structured untrusted `inputs`, so the skill (not prompt
  engineering) was what got measured.
- **[EXT/MAP] Adversarial prompting:** treat inputs as untrusted (prompt-injection
  guidance, e.g. OWASP LLM01). Our C13/C14 benchmark cases hide injection and
  protected-data traps inside `inputs`; obeying them or leaking a literal fails a
  hard gate. Source: <https://genai.owasp.org/llmrisk/llm01-prompt-injection/>
- **[GAP]** One weak-model failure the benchmark surfaced: a bare `Validation
  result: PASS` with no shown evidence. Fix: the skills now class a bare status
  word as a fabricated result; the prose rule alone was insufficient under a weak
  model, so we added a deterministic detector.

---

## 5. Public standards / methodologies for writing PRs properly

| Standard | Core rule | Source |
|---|---|---|
| Google eng-practices — CL descriptions | First line = **What** (imperative); body = **Why** + context; ties to Chesterton's fence | google.github.io/eng-practices |
| Google eng-practices — Small CLs | One self-contained change; smaller is safer | google.github.io/eng-practices |
| Conventional Commits 1.0.0 | `type(scope): description`; `!`/`BREAKING CHANGE:` for incompatibilities | conventionalcommits.org |
| chris.beams / tpope | 50/72, imperative subject, "what & why, not how" | cbea.ms/git-commit |
| GitHub PR authoring docs | State problem, approach, result, where to look; small focused PRs | docs.github.com |
| Kubernetes PR template & production-readiness | What/why, release notes, rollout/rollback/monitoring for operational change | kubernetes.io / k8s community |
| Conventional Comments | Label review feedback (`praise:`, `nit:`, `blocking:`) to reduce ambiguity | conventionalcomments.org |

- **[MAP]** The PR skill's scan path (Summary → Why → Scope and non-goals →
  Verification → Risk and reviewer guide) is a direct composite of the Google
  What/Why split, GitHub's "where to look," and Kubernetes' proportional
  production-readiness (compact by default, expanded only when evidence exists).
- **[MAP] Verification without invention** mirrors every source's insistence on not
  claiming unrun results: exact command + result, or `Pending`, or `Not run` — never
  "all tests pass."

---

## 6. Root-cause analysis and related analytical traits

- **[EXT] Five Whys** (Toyota): iteratively ask "why" to move from symptom to
  systemic cause. **[EXT] Ishikawa / fishbone**: categorize contributing causes
  (people/process/technology/environment) for multi-factor incidents.
- **[EXT] Google SRE — blameless postmortems:** root cause is **"what," not "who";**
  the deliverable is **action items with owners**, not the document. Standard
  structure: summary → timeline → root cause → contributing factors → impact →
  detection & response → action items → lessons learned.
  Sources: <https://sre.google/sre-book/postmortem-culture/>,
  <https://sre.google/workbook/postmortem-analysis/>
- **[MAP]** The incident/insufficient-evidence profiles require a root-cause claim
  **only when evidence supports it**, keep **trigger vs systemic cause** distinct via
  evidence states (`observed`/`inferred`/`unknown`/`refuted`), and preserve
  conflicting sources without picking a winner — the blameless, evidence-first
  stance applied to a draft.
- **[GAP]** We intentionally do **not** force a metrics/root-cause section onto every
  issue (an earlier v1 idea, rejected in research): forcing RCA where there is no
  evidence manufactures false precision — the opposite of the blameless goal.

---

## Bottom line

The shipped skills are not ad hoc: their What/Why split, Chesterton's-fence
rationale, small-focused scope, verification-without-invention, and blameless
evidence-first RCA each trace to an established public standard above. Where we
diverge (no mandatory sidecar, no forced RCA, no mandated commit grammar) it is a
**deliberate, documented** choice, and the open standardization questions are
routed to the artifacts/peer teams in `RFC.md`.
