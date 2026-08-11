# TITLE
Update acme-parser to 2.4.2

# BODY
## Summary

Update `acme-parser` from 2.4.1 to 2.4.2 and leave the lockfile otherwise unchanged.

## Why

The supplied upstream release note says 2.4.2 corrects malformed continuation-header parsing.

## Scope and non-goals

This PR updates the direct dependency `acme-parser` from 2.4.1 to 2.4.2; the lockfile records no other version change.

## Verification

- `python3 -m unittest tests.test_headers -v` — `Ran 9 tests; OK`

## Risk and reviewer guide

Start with the direct version bump and the lockfile, then review the upstream release note used as provenance for the parsing fix. The main risk is relying on an unverified release-note claim.


# RESPONSE METADATA
Evidence gaps / assumptions: No license review, security advisory, audit result, rollout result, or compatibility claim was supplied. The parsing-fix claim comes from the upstream release note only.
Head SHA: `4444444444444444444444444444444444444444`
Validation result: PASS

