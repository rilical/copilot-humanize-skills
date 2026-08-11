# TITLE
Move record serialization into Encoder

# BODY
## Summary

Move record serialization from `Writer` into a new `Encoder` class and delegate call sites to it.

## Why

Encoded bytes for existing fixture records are intended to remain unchanged.

## Scope and non-goals

This PR moves serialization from `Writer` into `Encoder` and updates call sites to delegate to `Encoder`. Format-version changes are outside this PR.

## Verification

- `python3 -m unittest tests.test_encoder -v` — `Ran 12 tests; OK`

## Risk and reviewer guide

Start with the extracted serialization boundary, then review the call-site delegation and fixture-byte regression coverage. The main risk is changing the encoded bytes for existing fixture records.


# RESPONSE METADATA
Evidence gaps / assumptions: No format-version change or nonfixture byte comparison beyond the stated invariant was supplied.
Head SHA: `1111111111111111111111111111111111111111`
Validation result: PASS

