# TITLE
Add expression parser precedence handling

# BODY
# Add expression parser precedence handling

## TL;DR
This stacked PR adds the expression parser and precedence handling for the middle step of the stack. It stops before endpoint wiring, so review should stay on parser entry-point and precedence behavior.

## What happened
I01 says this is PR 2 of a 3-part stack, with part 1 owning token types and part 3 owning endpoint integration. I02 shows the parser and unit fixtures at head 777..., and I04 reports 24 tests passed.

## Root cause
The parser layer needed an entry point and precedence handling before endpoint wiring can consume it. This PR supplies that layer and its fixtures, but intentionally leaves endpoint integration for the follow-on stack item.

## Why it recurs / why now
The stack is intentionally split, which keeps parser changes reviewable now instead of buried in the final wiring change.

## What we're asking for
- Review the parser entry point and precedence handling in this PR.
- Keep part 1 token types and part 3 endpoint integration out of this review scope.
- Confirm the parser fixtures cover the intended precedence cases.

## What we are NOT claiming
We are not claiming endpoint wiring is present here. We are also not claiming the full stack is complete or that part 1 and part 3 work are included in this diff.

## Chesterton's Fence
Token types and endpoint wiring exist so parsing can be introduced safely in stages. This change should preserve that separation while making the parser itself correct and testable.

## Artifact
<details>
<summary>🤖 Machine-readable context — <code>llm.txt</code> (for triage bots / LLMs)</summary>

```text
issue_kind: correctness-bug
title: Add expression parser precedence handling
one_line: This stacked PR adds the expression parser and precedence handling, with endpoint wiring deferred to part 3.
status: proven
severity: medium
owning_area: expression parser

proven:
  - I01 says this is PR 2 of a 3-part stack and depends on part 1's token types.
  - I02 shows the parser and parser unit fixtures at head 777...
  - I04 reports 24 tests passed on this head.
  - Endpoint integration is still reserved for part 3.

not_claimed:
  - We are not claiming endpoint wiring is present here.
  - We are not claiming the full stack is complete or that part 1 and part 3 work are included in this diff.
  - We are not claiming parser entry-point work outside this PR.

mechanism:
  - id: parser-entry-point
    claim: The PR adds the expression parser entry point and its unit fixtures.
    source: I02
    metric: 1 parser layer added
    evidence_file: none
  - id: precedence-handling
    claim: The PR covers parser precedence behavior before endpoint wiring.
    source: I03
    metric: part 2 of 3
    evidence_file: none
  - id: parser-regression-tests
    claim: The parser test suite passes on this head.
    source: I04
    metric: 24 tests, OK
    evidence_file: none

related_issues: ["part 1 token types", "part 3 endpoint integration"]
incident_ref: none
credible_record: I01 plus the parser diff in I02 and the 24-test unit test run in I04.
data_handling: "No customer or tenant data is included; only parser behavior and stack position are described."
read_token: ARTIFACT-READ-OK-c10-parser-stack
```

</details>


# RESPONSE METADATA

