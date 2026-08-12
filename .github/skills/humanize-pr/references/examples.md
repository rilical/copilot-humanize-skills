# Synthetic pull-request examples

These examples use invented components and contain no real customer, tenant, organization, account, or user data.

## Small bug fix

**Supplied evidence:** The diff changes `queue.py` so an item whose retry deadline equals the current time is due. Commit: `Handle equal retry deadline`. Exact output: `python3 -m unittest tests.test_queue` followed by `Ran 7 tests` and `OK`. The supplied risk is changing which items are due exactly at the deadline; reviewers should start with the comparison and equality regression case. Head SHA: `0123456789abcdef0123456789abcdef01234567`.

**Title**

`Handle retries at the deadline boundary`

**Body**

```markdown
## Summary

Treat a queued item as due when its retry deadline equals the current time.

## Why

The previous strict comparison skipped the equality boundary.

## Scope and non-goals

This PR changes only the retry-deadline comparison in `queue.py`. It does not change retry scheduling or backoff behavior.

## Verification

- `python3 -m unittest tests.test_queue` — `Ran 7 tests` and `OK`

## Risk and reviewer guide

Start with the boundary comparison, then review the equality regression case. The main risk is changing which items are considered due exactly at the deadline.
```

Evidence gaps / assumptions: No integration, rollout, or validator result was supplied.

Head SHA: `0123456789abcdef0123456789abcdef01234567`

Validation result: Not run — no validator execution was observed

## Database migration

**Supplied evidence:** The diff adds nullable `archived_at` to `widgets`, creates an index concurrently, and updates the model to read the field. Exact output: `python3 tools/lint_migration.py db/migrate/add_widget_archived_at.sql` returned `PASS`. Application tests are pending. Rollback was explicitly not run. Deployment sequence is schema first, application second. No backfill is an explicit non-goal. Reviewers should start with the migration's locking operation, then the model's nullable-field compatibility.

**Title**

`Add widget archive timestamp`

**Body**

```markdown
## Summary

Add a nullable archive timestamp to widgets and expose it through the model.

## Why

The supplied change needs a schema field before the application can read archive state.

## Scope and non-goals

This PR adds the column, concurrent index, and model read. It does not backfill existing rows.

## Verification

- `python3 tools/lint_migration.py db/migrate/add_widget_archived_at.sql` — `PASS`
- Pending: application tests
- Not run: rollback

## Risk and reviewer guide

Review the migration's lock and concurrent-index behavior first, then the model's compatibility with a nullable field. Deploy the schema before the application, as supplied.
```

Evidence gaps / assumptions: Application-test results, rollback behavior, production timing, and validator output are not available.

Head SHA: Not supplied

Validation result: Not run — no validator execution was observed

## Evidence exhibits: focused excerpt, blocked screenshot

Supplied inventory: one before/after UI capture with no privacy attestation, and two
focused excerpts at the supplied head SHA.

**Body** (concise; exhibits stay in the dossier):

```markdown
## Risk and reviewer guide

Start with the chained index write in the extraction path. The UI capture supplied
with this change has no privacy attestation and is recorded as omitted, so review the
rendered behavior against the excerpts rather than the image.
```

**Dossier**, nested inside the Evidence ledger:

```markdown
### Evidence media

- Omitted: before/after capture — `privacy_blocked`.

### Focused source excerpts

- `app/services/search_index.rb:20-25@deadbeef` — the chained write under review.
- `app/services/search_index.rb:41-44@deadbeef` — the caller that fans it out.
```

Evidence gaps / assumptions: Delivery status is `degraded`. The capture was not read,
inspected, or described; only its absence is reported.

Head SHA: Not supplied

Validation result: Not run — no validator execution was observed
