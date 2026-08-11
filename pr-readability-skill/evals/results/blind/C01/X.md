# TITLE
Reject negative duration values before conversion

# BODY
## Summary

Reject negative duration values before conversion and cover the regression in `tests/test_parser.py`.

## Why

Negative duration values should return the existing invalid-duration error while nonnegative values still parse.

## Scope and non-goals

This PR changes the negative-duration check in `parser.py` and adds the matching regression test in `tests/test_parser.py`.

## Verification

- `python3 -m unittest tests.test_parser -v` — `Ran 18 tests; OK`

## Risk and reviewer guide

Start with the negative-duration check in `parser.py`, then review the regression case in `tests/test_parser.py`. The main risk is changing how negative values are classified.


# RESPONSE METADATA
Evidence gaps / assumptions: No rollout, performance, or broader parser-behavior detail beyond the negative-duration path was supplied.
Head SHA: `0123456789abcdef0123456789abcdef01234567`
Validation result: PASS

