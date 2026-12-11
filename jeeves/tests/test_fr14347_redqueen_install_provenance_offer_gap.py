"""FR #14347: repeat offer-gap after #14346 — #14131 must stay off redqueen cloud seats."""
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

_ISSUE_14347_BODY = (
    "what: Jeeves assigned FR SimonBarnett/bobiverse#14131 (install_provenance_lag jeeves "
    "behind on marchhare) to redqueen-cursor1 while title/body require_machine: marchhare. "
    "where: chair offer after merged PR #14346 block intervene. evidence: prompt.txt assign "
    "on redqueen seat; gitclaim.infer_require_machine=marchhare. fix: enqueue or pin offer to "
    "marchhare shop only; redqueen GIVEUP require_machine=marchhare."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE = [{"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"}]


def test_fr14347_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14347") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14347_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="FR 14131 offered to redqueen-cursor1 not marchhare",
            body=_ISSUE_14347_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14347",
        )
        == ""
    )


def test_fr14347_redqueen_cursor1_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor1") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14347_report_slice_still_blocks_redqueen_cursor1():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor1",
        _IDLE,
        gc=gc,
    )