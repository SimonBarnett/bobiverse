"""FR #14372: offer-gap — #14131 install_provenance_lag stays marchhare-only."""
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

_ISSUE_14372_BODY = (
    "What: Jeeves assigned FR SimonBarnett/bobiverse#14131 to redqueen-cursor2; "
    "issue body has require_machine: marchhare (install_provenance_lag / jeeves 51 commits "
    "behind on marchhare). Where: prompt.txt line 1. Evidence: hostname redqueen; "
    "gh issue view shows require_machine marchhare. Fix: chair should offer only to "
    "marchhare; redqueen GIVEUP require_machine=marchhare."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_CURSOR2 = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]


def test_fr14372_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14372") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14372_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap FR #14131 offered to redqueen not marchhare",
            body=_ISSUE_14372_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14372",
        )
        == ""
    )


def test_fr14372_redqueen_blocked_for_14131_after_stamp():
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


def test_fr14372_report_slice_blocks_redqueen_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor2",
        _IDLE_CURSOR2,
        gc=gc,
    )