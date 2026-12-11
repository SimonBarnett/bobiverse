"""FR #14358: repeat offer-gap — #14131 must stay off redqueen-cursor2."""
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


def test_fr14358_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14358") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14358_offer_gap_receipt_unpinned():
    title = "offer gap FR #14131 offered to redqueen marchhare-pinned install"
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14358_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14358",
        )
        == ""
    )
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14358_BODY + "\nrequire_machine: marchhare\n",
            labels=("via-intake", "needs-marchhare"),
            repo="SimonBarnett/bobiverse",
            ident="#14358",
        )
        == ""
    )
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14358",
        "task": "FR",
        "title": title,
        "body": _ISSUE_14358_BODY,
        "labels": ["via-intake", "needs-marchhare"],
        "require_machine": "marchhare",
        "require_machine_operator": "1",
    }
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == ""


def test_fr14358_redqueen_cursor2_blocked_for_14131_after_stamp():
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


def test_fr14358_report_slice_blocks_redqueen_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor2",
        _IDLE_CURSOR2,
        gc=gc,
    )