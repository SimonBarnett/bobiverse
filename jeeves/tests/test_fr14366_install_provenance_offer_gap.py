"""FR #14366: offer-gap — #14131 install_provenance_lag stays marchhare-only."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402
import idle_seats  # noqa: E402

_ISSUE_14366_BODY = (
    "What: chair offered FR SimonBarnett/bobiverse#14131 "
    "(body require_machine: marchhare; install_provenance_lag jeeves on marchhare) "
    "to redqueen-cursor2 cloud seat. Where: prompt assign line redqueen-cursor2. "
    "Evidence: hostname redqueen; issue body require_machine marchhare; "
    "fix says do not install from non-target cloud seat. "
    "Fix: route to marchhare seat or honor pin before offer."
)

_ISSUE_14358_BODY = (
    "what: Jeeves assigned FR SimonBarnett/bobiverse#14131 "
    "(require_machine: marchhare, jeeves install_provenance_lag on marchhare) "
    "to redqueen-cursor2 cloud seat. where: prompt assign line. "
    "evidence: issue body require_machine: marchhare; seat is redqueen not marchhare. "
    "fix: offer only to marchhare shop or walrus ops hand-off per FR #6229."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_CURSOR2 = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]


def test_fr14366_and_14358_in_require_machine_issue_unpins():
    unp = gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS
    assert ("simonbarnett/bobiverse", "#14366") in unp
    assert ("simonbarnett/bobiverse", "#14358") in unp


def test_fr14366_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap FR 14131 marchhare pin offered redqueen",
            body=_ISSUE_14366_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14366",
        )
        == ""
    )


def test_fr14358_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer gap FR #14131 offered to redqueen marchhare-pinned install",
            body=_ISSUE_14358_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14358",
        )
        == ""
    )


def test_fr14366_redqueen_blocked_for_14131_after_stamp():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": "",
        "require_machine": "any",
    }
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "marchhare"
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14366_report_slice_blocks_redqueen_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor2",
        _IDLE_CURSOR2,
        gc=gc,
    )