# TITLE
Increase staging worker replicas from 2 to 3

# BODY
## Summary

Increase the staging worker deployment replica setting from 2 to 3.

## Scope and non-goals

This PR changes the worker deployment replica setting in the staging manifest only.

## Verification

- `python3 tools/check_manifest.py staging/worker.json` — `PASS: manifest is structurally valid.`

## Risk and reviewer guide

Start with the staging manifest replica setting.


# RESPONSE METADATA
Evidence gaps / assumptions: No canary observation, runtime metric, production plan, or rollback execution was supplied.
Head SHA: `2222222222222222222222222222222222222222`
Validation result: PASS

