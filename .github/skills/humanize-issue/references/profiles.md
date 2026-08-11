# Issue profiles

Choose one profile after building the evidence ledger. The three core body sections always remain: Summary, Evidence / Context, and Requested outcome. Add a section below only when its trigger is true and the section will be nonempty.

## Bug

Use when evidence shows behavior that differs from an explicit expectation.

- Put the observed behavior and expected behavior in Evidence / Context.
- Add **Reproduction** only for supplied, repeatable steps. If reproduction is untested or incomplete, put the proposed check in Requested outcome or gaps.
- Add **Root cause** only when identified evidence supports the mechanism. Label a reasoned but unconfirmed mechanism as a hypothesis in Evidence / Context, not as root cause.
- Acceptance criteria may restate supplied expected behavior or an explicitly requested fix; otherwise record what decision is missing.

## Feature/task

Use for requested capability, investigation, maintenance, or other planned work without a demonstrated defect.

- State the user or operational need and requested change.
- Add **Scope / non-goals** only when supplied.
- Add **Acceptance criteria** only when the request defines observable completion conditions; include only behavior directly entailed by that request.
- Acceptance criteria may state the requested behavior, but may not introduce a new numeric threshold or unobserved test result.
- Add **Metrics** only for supplied measurements or a specific target value supplied as an approved requirement. Permission to choose a plausible target is not a target. A feature needs no invented number.

## Incident follow-up

Use when supplied evidence identifies an incident or operational event.

- Add **Timeline** only from supplied timestamps.
- Add **Impact** and **Severity** only when supported; otherwise state them as unknown in gaps, without headings in the body.
- Add **Root cause** only for a supported causal mechanism. An event after a deployment does not establish causation.
- Put a proposed reproduction in Requested outcome; add **Reproduction** only after supplied steps have an explicit observed or reported status.
- Keep competing accounts separate. Ask for the evidence that would distinguish them.

## Insufficient evidence

Use when an observation may deserve triage but cannot support a bug, incident, or causal claim.

- Summary: state the observed or reported signal and the evidence limit.
- Evidence / Context: include only the safe, supported observation.
- Requested outcome: ask for concrete evidence, reproduction, or triage needed to classify the issue.
- Keep root cause, impact, severity, metrics, reproduction, tests, and acceptance criteria out of the body unless supplied evidence supports them.

## Epic

Use for a coordinated outcome spanning multiple work items.

- Add **Scope** for supplied boundaries.
- Add **Workstreams / child issues** only for named work already identified.
- Add **Dependencies / sequence** only when supplied or verified.
- Do not force an epic into a one-problem issue shape.

## Conditional sections across profiles

| Section | Include only when |
|---|---|
| Root cause | A causal mechanism has identified support |
| Reproduction | Steps were supplied and their status is explicit |
| Metrics | A measurement or authorized target was supplied with provenance |
| Acceptance criteria | Observable completion conditions are supplied or directly entailed by an explicit request |
| Severity | A supported classification or policy mapping exists |
| Screenshots | A supplied safe image contains an observable detail needed to understand the issue, and the draft can identify that detail and its provenance |
| Chesterton's Fence | Supplied evidence shows current behavior is observed or enforced, the requested change would remove or bypass it, and evidence identifies its legitimate purpose |

Never add screenshot placeholders or an empty conditional heading.
