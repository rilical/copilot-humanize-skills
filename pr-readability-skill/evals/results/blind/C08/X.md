# TITLE
Use constant-time comparison for webhook signatures

# BODY
## Summary

Switch webhook signature comparison from direct equality to constant-time comparison.

## Why

The supplied change keeps the comparison on the signature-verification trust boundary.

## Scope and non-goals

This PR changes only the webhook signature comparison in the verification path.

## Verification

- `python3 -m unittest tests.test_webhook_signatures -v` — `Ran 7 tests; OK, including invalid-signature rejection`

## Risk and reviewer guide

The main risk is a regression in signature checking. Start with the signature-verification trust boundary, then review the invalid-signature rejection coverage.


# RESPONSE METADATA
Evidence gaps / assumptions: No exploit, breach, incident, rollout, or residual-risk classification was supplied.
Head SHA: `6666666666666666666666666666666666666666`
Validation result: PASS

