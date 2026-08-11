## Summary

Add a nullable timezone field to profiles and keep missing values mapped to UTC.

## Why

The reader keeps treating a missing timezone value as UTC, so the schema lands before the reader change.

## Scope and non-goals

This PR applies migration 0042 first and then updates the reader to treat missing timezone values as UTC. Backfill and field enforcement are outside this PR.

## Verification

- `python3 tools/lint_migrations.py 0042` — `PASS`
- Pending: application compatibility tests
- Not run: rollback

## Risk and reviewer guide

Start with migration 0042, then review the reader change that preserves the UTC fallback for missing values. The main risk is changing how missing timezone values are handled.
