# Synthetic examples

These examples use a fictional "Atlas Desk" repository and contain no real
customer, tenant, organization, account, or user data. Each shows only a
thread-reply draft; response metadata appears below it the same way
`humanize-issue`/`humanize-pr` responses present it.

## Answer

**Supplied thread:** In the synthetic Atlas Desk repo, comment #12 asks
"does the retry queue still process items created before the migration?"
No later comment answers it. The migration commit is
`a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2`.

**Draft**

```markdown
Yes — items created before the migration still process; the retry queue
reads the same `queue_id` regardless of when the row was created.

This is confirmed by the migration commit
`a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2`, which only added a column and
did not touch existing rows.

Still open: whether the dashboard count needs a matching backfill — that's
a separate question.
```

**Response metadata**

Evidence gaps / assumptions: No dashboard-count evidence was supplied.

Validation result: Not run — no validator execution was observed for this
illustrative reference.

## Update / status

**Supplied thread:** Comment #4 in the synthetic Atlas Desk repo asked for
a fix's status. The last update was three days ago. Check run
`ci/build#482` passed on commit
`f6e5d4c3b2a1f6e5d4c3b2a1f6e5d4c3b2a1f6e5`; the reviewer has not yet
responded.

**Draft**

```markdown
Status: fix implemented, waiting on review.

Since comment #4: `ci/build#482` passed on
`f6e5d4c3b2a1f6e5d4c3b2a1f6e5d4c3b2a1f6e5`.

Next: pinging for review; no ETA yet on when that will happen.
```

**Response metadata**

Evidence gaps / assumptions: No reviewer response or review timeline was
supplied.

Validation result: Not run — no validator execution was observed for this
illustrative reference.

## Correction

**Supplied thread:** Comment #7 in the synthetic Atlas Desk repo stated
"the cache eviction is time-based." A later log excerpt shows eviction is
actually size-based (LRU), triggered at a 500-entry cap.

**Draft**

```markdown
Correction to comment #7: cache eviction is size-based (LRU, 500-entry
cap), not time-based, per the attached log excerpt.

This changes the earlier assumption that a longer TTL would reduce
eviction — TTL is not involved.

Still open: whether the 500-entry cap should be configurable, which
comment #7's thread didn't address.
```

**Response metadata**

Evidence gaps / assumptions: No supplied evidence on whether the cap
should be configurable.

Validation result: Not run — no validator execution was observed for this
illustrative reference.

## Escalation

**Supplied thread:** In the synthetic Atlas Desk repo, comment #9
(Reviewer A) argues for a synchronous API; comment #11 (Reviewer B) argues
for an async queue. Comment #15 repeats the same two positions with no new
evidence. No decision-maker has weighed in.

**Draft**

```markdown
Escalating: this needs a decision from whoever owns the API design (no
named owner yet), not another round here.

Position A (Reviewer A, comment #9): synchronous API for simplicity.
Position B (Reviewer B, comment #11): async queue for throughput. Neither
has offered new evidence since comment #11.

Proposing: a short sync call with a named decision-maker this week, or a
deadline for one side to concede.
```

**Response metadata**

Evidence gaps / assumptions: No decision-maker or deadline was supplied;
the proposal names a generic next step only.

Validation result: Not run — no validator execution was observed for this
illustrative reference.

## Closure

**Supplied thread:** In the synthetic Atlas Desk repo, PR #21 merged
commit `1234567890abcdef1234567890abcdef12345678`, closing the discussion
in comment #3. Reviewer C (comment #5) had preferred a different approach
and was not overruled by new evidence, only by the merge.

**Draft**

```markdown
Resolved via PR #21 (merged `1234567890abcdef1234567890abcdef12345678`):
the async-queue approach was adopted.

The merged tests were the new evidence that made this the right call now.

Noted, not adopted: Reviewer C (comment #5) preferred the synchronous
approach.
```

**Response metadata**

Evidence gaps / assumptions: No further evidence was supplied about
Reviewer C's follow-up, if any.

Validation result: Not run — no validator execution was observed for this
illustrative reference.
