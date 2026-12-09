"""FR #14241: #14131 install_provenance_lag must not offer to redqueen cloud seats."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402

_ISSUE_14241_BODY = (
    "what: Jeeves assigned FR SimonBarnett/bobiverse#14131 to redqueen-cursor2 cloud seat; "
    "issue body requires require_machine: marchhare (jeeves fleet update on marchhare, "
    "51 commits behind). where: prompt.txt assign + issue 14131 body. evidence: seat nick "
    "redqueen-cursor2; fix is explicit Do not install from a non-target cloud seat. "
    "action: redqueen-cursor2 GIVEUP require_machine=marchhare; chair should offer to "
    "marchhare only."
)


def test_fr14241_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer gap: FR 14131 install_provenance_lag offered redqueen-cursor2",
            body=_ISSUE_14241_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14241",
        )
        == ""
    )


def test_fr14131_hard_pin_blocks_redqueen():
    assert (
        gitclaim.row_require_machine(
            {
                "repo": "SimonBarnett/bobiverse",
                "id": "#14131",
                "title": "jeeves install on marchhare is 51 commits behind tip",
                "body": "short queue body",
                "require_machine": "",
            }
        )
        == "marchhare"
    )
    assert not gitclaim.seat_matches_require_machine("redqueen-cursor2", "marchhare")
    assert gitclaim.seat_matches_require_machine("marchhare-cursor1", "marchhare")


def test_fr14241_resync_refresh_repins_stale_install_row():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": "stale",
        "labels": ["feature-request", "via-intake"],
        "require_machine": "any",
    }
    claim = gitclaim.GitClaim(
        repo="SimonBarnett/bobiverse",
        task="FR",
        id="#14131",
        event="issues",
        action="opened",
        line="",
        title=row["title"],
        body=(
            "require_machine: marchhare\n\n"
            "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
            "## What\ninstall_provenance_lag EXIT 1.\n\n"
            "## Evidence\nfingerprint install_sha_behind_tip:marchhare:51.\n"
        ),
        labels=row["labels"],
        state="open",
    )
    row["body"] = gitclaim._body_for_queue(claim.body)
    row["labels"] = list(claim.labels)
    gitclaim._maybe_pin_install_provenance_lag_row(row)
    gitclaim._stamp_require_machine(row, claim)
    assert row.get("require_machine") == "marchhare"
    assert any(str(x).lower() == "needs-marchhare" for x in (row.get("labels") or []))