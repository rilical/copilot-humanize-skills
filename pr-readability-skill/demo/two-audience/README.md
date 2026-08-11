# Two-audience demo: what lands in the issue vs. the attached artifact

Same evidence, split by failure mode. The **human body** (`issue-body.md`) is what a
person reads on the issue — slim, prioritized, scannable. The **machine context**
(`context.artifact.json`) is what gets attached as a linked **issue artifact** (via
the host's approval-gated artifacts feature) — typed, identifier-anchored,
exhaustive. Neither invents anything the evidence didn't supply.

| Trait | Human body | Machine artifact |
|---|---|---|
| Optimizes against | reader quitting | model inferring |
| Length | ~600 chars, most-important first | as long as needed, exhaustive |
| Claim status | in prose | typed enum per claim |
| Identifiers | named once | every referent pinned (`sources`, ids) |
| Unknowns | one honest line | full `unknowns[]` list |

Validate both together:

```bash
python3 pr-readability-skill/scripts/validate_draft.py --kind issue \
  --title-file pr-readability-skill/demo/two-audience/issue-title.txt \
  --body pr-readability-skill/demo/two-audience/issue-body.md \
  --policy pr-readability-skill/policy/policy.example.json \
  --context pr-readability-skill/demo/two-audience/context.artifact.json
```

The skill emits both; it never attaches the artifact or claims to have. Attachment
is a separate, human-approved step.
