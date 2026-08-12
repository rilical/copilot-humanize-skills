# Synthetic examples

These examples contain no real customer, tenant, organization, account, or user data.

### Positive architecture / design decision

**Supplied evidence:** The synthetic Atlas Desk team proposes switching background job retries from a fixed 3-attempt limit to exponential backoff capped at 5 attempts. The current retry limit is a simple integer setting in `job_config.yaml`, not a contract with external callers. A named engineer proposed keeping the fixed limit but adding jitter instead, citing lower implementation risk. The requester asked for a decision by the next sprint review, two weeks out.

**Title**

`Authorize exponential backoff for Atlas Desk job retries`

**Body**

```markdown
<!-- Body-only copy; see .github/skills/humanize-explanation/references/examples.md for full-response examples with title and metadata. -->
## TL;DR

Approve switching Atlas Desk's background job retries from a fixed 3-attempt limit to exponential backoff capped at 5 attempts.

## Evidence

The current retry limit is a simple integer setting in `job_config.yaml` with no external contract on it (observed). The proposed change caps backoff at 5 attempts (reported).

## Why not alternatives

A named engineer proposed keeping the fixed limit but adding jitter instead, citing lower implementation risk (reported). No other alternative was supplied.

## What I need from you

Approve the exponential-backoff change by the next sprint review, two weeks out. This is a two-way-door change: the retry setting can be reverted without an external contract to unwind.
```

**Response metadata**

**Evidence gaps / assumptions:** No performance or reliability metric was supplied for either option; the comparison rests on the stated implementation-risk rationale only.

**Validation result:** Not run — no validator execution was observed for this illustrative reference.

### Insufficient evidence

**Supplied evidence:** A leadership message states the synthetic Atlas Desk team is already moving to a new queue provider and asks for a write-up "so it looks reviewed." No mechanism, alternative, or supporting evidence is present beyond that message.

**Title**

`Gather evidence for the Atlas Desk queue-provider migration`

**Body**

```markdown
## TL;DR

A queue-provider migration was reported as already underway. The current evidence does not support a real decision request.

## Evidence

Only a leadership message stating the intended migration is supplied (reported). No mechanism, alternative evaluation, or supporting evidence was supplied.

## What I need from you

Supply the mechanism, at least one considered alternative, and supporting evidence before this can be drafted as a real decision request.
```

**Response metadata**

**Evidence gaps / assumptions:** No mechanism, alternative, or evidence beyond the leadership message was supplied; no prior approval is stated or implied.

**Validation result:** Not run — no validator execution was observed for this illustrative reference.
