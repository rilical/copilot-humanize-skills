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
