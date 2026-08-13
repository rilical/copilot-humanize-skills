# Synthetic review-digest examples

These examples use invented components and contain no real customer,
tenant, organization, account, or user data.

## Routine: single blocking finding plus a nit

**Supplied evidence:** Reviewer `@priya` commented on `pagination.py:40`
at head SHA `bbb2222dd...`: "This drops the last page when `total %
page_size == 0` — off-by-one, needs a fix before merge." Reviewer `@dana`
left a separate nit on `utils.py:12`: "nitpick: rename `tmp` to `buffer`
for clarity." No positive comments were supplied.

```markdown
Needs changes before merge

This is a draft synthesis of supplied review feedback, not a submitted
review; this is not GitHub's own review-decision vocabulary
(Comment/Approve/Request changes), and no review action was taken.

## Must-fix

- `pagination.py:40` (head `bbb2222dd...`) — @priya, observed, reviewer
  severity: blocking. Off-by-one: the last page is dropped when
  `total % page_size == 0`.

## Consider

- `utils.py:12` (head `bbb2222dd...`) — @dana, observed, reviewer
  severity: nit. Rename `tmp` to `buffer` for clarity.

Evidence gaps / assumptions: No CI or bot findings were supplied.

Head SHA: bbb2222dd...

Review sources: @priya (reviewer), @dana (reviewer)

Validation result: Not run — no validator execution was observed

Action taken: None — draft only. No review was submitted.
```

## Multi-reviewer conflicting: both sides preserved

**Supplied evidence:** On `retry.py:20` at head SHA `ccc3333ee...`,
reviewer `@morgan` said "this retry pattern is fine, matches the rest of
the file." Reviewer `@sam` said, on the same line, "this is a bug — it
retries forever on a 4xx." Neither is withdrawn.

```markdown
Needs changes before merge

This is a draft synthesis of supplied review feedback, not a submitted
review; this is not GitHub's own review-decision vocabulary
(Comment/Approve/Request changes), and no review action was taken.

## Must-fix

- `retry.py:20` (head `ccc3333ee...`) — @sam, reported, reviewer severity:
  blocking. Retries forever on a 4xx response.

## Questions

- `retry.py:20` (head `ccc3333ee...`) — @morgan, reported, disagrees with
  @sam's finding above: considers the retry pattern consistent with the
  rest of the file. This conflict is preserved, not resolved; verify
  which reviewer's read is correct before merging.

Evidence gaps / assumptions: The two reviewers were not reconciled by
either of them; no tie-breaker was supplied.

Head SHA: ccc3333ee...

Review sources: @sam (reviewer), @morgan (reviewer)

Validation result: Not run — no validator execution was observed

Action taken: None — draft only. No review was submitted.
```

This is deliberately unlike `humanize-pr`'s worked examples: those draft a
PR body from a diff and its own verification output; this draft never
looks at the diff directly — it synthesizes only the review feedback the
author supplied.
