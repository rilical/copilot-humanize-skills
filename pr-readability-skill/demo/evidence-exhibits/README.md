# Evidence exhibits demo: a degraded package that still tells the truth

A sanitized search-index investigation, carried end to end. Four screenshots and two
source excerpts went in; one screenshot came out as an exhibit, two were withheld with
typed reasons, and one was a byte-identical resubmission that coalesced into the first.
The result is a `degraded` delivery status, which is the honest outcome — material
evidence existed that could not be delivered.

Every value here is synthetic. No organization, host, repository, dashboard, person, or
production system is named, and the counts describe this demo alone.

## Files

| File | What it is |
|---|---|
| `issue-title.txt` | The factual title |
| `issue-body.md` | What a person reads — 780 characters, no exhibits pasted in |
| `context.artifact.json` | The machine context at `schema_version` 2, carrying `evidence_inventory` and `evidence_exhibits` |
| `dossier.md` | The rendered reviewer dossier, with exhibits nested inside the Evidence ledger |
| `build_demo.py` | Regenerates all four from the test fixture |

## What happened to each candidate

| Candidate | Outcome | Why |
|---|---|---|
| Datadog composite | Included | A human attested it safe |
| Composite, resubmitted | Coalesced | Identical normalized locator; its claim was unioned into the survivor |
| Reporter's console view | Omitted `privacy_blocked` | No attestation was supplied, and `unknown` is not `safe` |
| Reporter's local capture | Omitted `unsupported_host_reference` | No resolvable HTTPS reference; the URL was not guessed or completed |
| Caller excerpt | Included | Focused acquired lines at the head SHA |
| Chaining excerpt | Included | Focused acquired lines at the head SHA |

Nothing here read, captured, uploaded, attached, or compared an image. The composite is
an exhibit because someone attested it, not because anything looked at it.

## Validate it

From the repository root:

```bash
python3 pr-readability-skill/scripts/validate_draft.py --kind issue \
  --title-file pr-readability-skill/demo/evidence-exhibits/issue-title.txt \
  --body pr-readability-skill/demo/evidence-exhibits/issue-body.md \
  --policy pr-readability-skill/policy/policy.example.json \
  --context pr-readability-skill/demo/evidence-exhibits/context.artifact.json \
  --dossier pr-readability-skill/demo/evidence-exhibits/dossier.md
```

Expect `PASS` and exit `0`. Without `--dossier` the dossier structure check does
not run and the validator returns `REVIEW`, which is the correct answer to an
unchecked package rather than a failure of this demo.
The validator reconciles `evidence_exhibits` against
`evidence_inventory` before it will say that: drop one omission, relabel a reason, or
invent a locator, and the package blocks.

`PASS` proves the package accounts for the inventory it was given. It does not prove
the inventory was complete, that the included screenshot shows what the claims say, or
that an `irrelevant` label was honest. Those still need a reviewer.

## Regenerate

```bash
cd pr-readability-skill
python3 demo/evidence-exhibits/build_demo.py
```

`tests/test_exhibit_validation.py` asserts the checked-in bytes match what that script
produces, so the demo cannot quietly drift from the code it demonstrates.
