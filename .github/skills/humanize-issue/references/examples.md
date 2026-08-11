# Synthetic examples

These examples contain no real customer, tenant, organization, account, or user data.

## Positive feature/task

**Supplied evidence:** In the synthetic Atlas Desk app, the command palette exists behind a toolbar button. Internal evaluators reported that mouse-only access interrupts keyboard workflows. The shortcut, telemetry, implementation location, and tests are not supplied.

**Title**

`Add keyboard access to the command palette`

**Body**

```markdown
<!-- Body-only copy; see .github/skills/humanize-issue/references/examples.md for full-response examples with title and metadata. -->
## Summary

Atlas Desk needs keyboard access to its existing command palette so keyboard-first users can open it without reaching for the toolbar.

## Evidence / Context

Internal evaluators reported that mouse-only access interrupts their workflow. The desired key combination and implementation location are not yet known.

## Requested outcome

- Select a nonconflicting shortcut.
- Connect it to the existing palette action.
```

**Response metadata**

**Evidence gaps / assumptions:** No usage metric, shortcut choice, source locator, or test result was supplied. No metric is required to request the feature.

**Validation result:** Not run — no validator execution was observed for this illustrative reference.

## Insufficient evidence

**Supplied evidence:** The synthetic Atlas Desk app displayed a generic retry banner once. No log, reproduction, impact count, test, source locator, or causal evidence is available.

**Title**

`Gather evidence for an Atlas Desk retry banner`

**Body**

```markdown
## Summary

Atlas Desk displayed a generic retry banner once. The current evidence does not establish a defect, impact, or cause.

## Evidence / Context

One occurrence was reported. No supporting log or repeat observation was supplied.

## Requested outcome

- Capture the time and action when the banner appears again.
- Collect the relevant safe logs.
- Attempt a controlled reproduction before classifying the issue.
```

**Response metadata**

**Evidence gaps / assumptions:** Frequency, impact, reproduction, root cause, and affected component are unknown.

**Validation result:** Not run — no validator execution was observed for this illustrative reference.
