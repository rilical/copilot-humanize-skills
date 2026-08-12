"""Regenerate the checked-in evidence-exhibits demo from the RCA fixture.

Run from `pr-readability-skill`:

    python3 demo/evidence-exhibits/build_demo.py

The demo is checked in so a reader can see the artifacts without running
anything; `tests/test_exhibit_validation.py` asserts the checked-in bytes
still match what this script produces, so the two cannot drift apart.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.fixtures.search_index_rca import build_search_index_rca  # noqa: E402
from humanize_common import exhibits, rendering  # noqa: E402

OUT = Path(__file__).resolve().parent


def build() -> dict:
    """Return the demo artifacts as `{relative name: file text}`."""

    case = build_search_index_rca(flagged_excerpt=False)
    selection = exhibits.select_exhibits(case.candidates)
    context = {
        "schema_version": 2,
        "object_type": "issue",
        "profile": "incident-followup",
        "title": case.issue_title,
        "summary": (
            "Sanitized extract shows index roots and members both higher at "
            "the end of the observed window; the chained write path is the "
            "leading, unconfirmed mechanism."
        ),
        "claims": [
            {
                "claim_id": "C-ROOTS",
                "status": "observed",
                "statement": (
                    "The extract covers about 56 roots at the end of the "
                    "observed window."
                ),
                "source": "S-DASHBOARD",
            },
            {
                "claim_id": "C-MEMBERS",
                "status": "observed",
                "statement": (
                    "Those roots hold roughly 24.8k members in total, up from "
                    "the start of the window."
                ),
                "source": "S-DASHBOARD",
            },
            {
                "claim_id": "C-CHAIN",
                "status": "inferred",
                "statement": (
                    "Chaining each index onto its parent would explain the "
                    "member growth; no run confirms it."
                ),
                "source": "S-REPOSITORY",
            },
        ],
        "sources": [
            {
                "source_id": "S-DASHBOARD",
                "reference": "https://github.example/dashboards/index-membership",
            },
            {
                "source_id": "S-REPORT",
                "reference": "https://github.example/reports/index-growth",
            },
            {
                "source_id": "S-REPOSITORY",
                "reference": "https://github.example/repository",
            },
        ],
        "unknowns": [
            "Whether the chained write executes outside this sanitized extract",
            "The privacy state of the reporter's console capture; no attestation was supplied",
            "The content of the local capture, which has no resolvable host reference",
            "Whether the member total warrants a growth bound",
        ],
        "privacy_review": {
            "reviewed": True,
            "notes": (
                "No organization, tenant, customer, person, host, or "
                "production system is named. One image was withheld for a "
                "missing attestation and one for an unresolvable host "
                "reference; neither was read or described."
            ),
        },
        "evidence_inventory": json.loads(
            json.dumps(exhibits.selection_to_dict(case.inventory))
        ),
        "evidence_exhibits": json.loads(
            json.dumps(exhibits.selection_to_dict(selection))
        ),
    }
    return {
        "issue-title.txt": case.issue_title + "\n",
        "issue-body.md": case.issue_body,
        "context.artifact.json": json.dumps(context, indent=2) + "\n",
        "dossier.md": rendering.render_dossier(
            selection=selection, **case.sections
        ),
    }


def main() -> None:
    for name, text in build().items():
        (OUT / name).write_text(text, encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main()
