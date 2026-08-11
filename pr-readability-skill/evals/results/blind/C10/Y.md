# TITLE
Add expression parser and unit fixtures

# BODY
## Summary

Add the expression parser and parser unit fixtures as part 2 of a 3-part stack.

## Why

This PR depends on part 1's token types and prepares the parser entry point and precedence handling before part 3 adds endpoint integration.

## Scope and non-goals

This PR adds the expression parser and parser unit fixtures only. It does not add endpoint wiring.

## Verification

- `python3 -m unittest tests.test_expression_parser -v` — `Ran 24 tests; OK on this head`

## Risk and reviewer guide

The main risk is a mismatch between parser behavior and the token types from part 1. Review part 1 token types first, then start with this PR's parser entry point and precedence handling, then compare the unit fixtures before part 3 endpoint integration.


# RESPONSE METADATA
Evidence gaps / assumptions: No later-stack integration check or rollout details were supplied.
Head SHA: `7777777777777777777777777777777777777777`
Validation result: PASS

