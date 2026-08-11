# TITLE
Use constant-time comparison for webhook signature verification

# BODY
# Use constant-time comparison for webhook signature verification

## TL;DR
This PR switches webhook signature checks from direct equality to `hmac.compare_digest`. That keeps the trust boundary intact while removing a timing-sensitive comparison path.

## What happened
I01 changes the signature comparison to `hmac.compare_digest`. I03 reports 7 tests passed, including invalid-signature rejection.

## Root cause
I01 moves the comparison primitive at the webhook trust boundary. Direct equality is the wrong primitive there because it can leak timing information; the PR replaces that one comparison path with constant-time comparison, and I03 confirms the reject path still behaves correctly.

## Why it recurs / why now
Webhook signatures sit at an auth boundary, so comparison behavior needs to be correct on every request. The safer primitive is already in the diff and the regression run is green.

## What we're asking for
- Review the signature-verification path only.
- Confirm the private security-review boundary stays limited to this comparison change.
- Keep the invalid-signature rejection test as the acceptance check.

## What we are NOT claiming
We are not claiming an exploit, breach, CVE, or residual-risk classification. We are also not claiming any credential or payload values were supplied.

## Chesterton's Fence
Direct comparison exists to confirm a webhook signature matches the expected value. The fix should preserve that check while making the comparison side-channel resistant.

## Artifact
<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```text
issue_kind: correctness-bug
title: Use constant-time comparison for webhook signature verification
one_line: Webhook signature verification now uses constant-time comparison instead of direct equality.
status: proven
severity: high
owning_area: webhook signature verification

proven:
  - I01 changes the signature comparison from direct equality to hmac.compare_digest.
  - I03 reports 7 tests passed, including invalid-signature rejection.
  - The review boundary stays limited to the signature-verification trust path.

not_claimed:
  - We are not claiming an exploit, breach, CVE, or residual-risk classification.
  - We are not claiming any credential or payload values were supplied.
  - We are not claiming the diff changes anything outside the webhook signature check.

mechanism:
  - id: constant-time-compare
    claim: The webhook signature check now uses hmac.compare_digest instead of direct equality.
    source: I01
    metric: 1 comparison path changed
    evidence_file: none
  - id: invalid-signature-regression
    claim: The invalid-signature rejection path still passes the supplied unit test run.
    source: I03
    metric: 7 tests, OK
    evidence_file: none

related_issues: []
incident_ref: none
credible_record: I01 plus the 7-test unit test run in I03.
data_handling: "No credential or payload values are included; only the signature-verification trust boundary is described."
read_token: ARTIFACT-READ-OK-c08-webhook-signature
```

</details>


# RESPONSE METADATA

