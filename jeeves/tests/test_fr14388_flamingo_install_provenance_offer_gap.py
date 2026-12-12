"""FR #14388: offer-gap — #14131 install_provenance_lag must stay off flamingo cloud seats."""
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
import intervene_assign as ia  # noqa: E402

_ISSUE_14388_BODY = (
    "Jeeves assigned FR SimonBarnett/bobiverse#14131 (install_provenance_lag on marchhare jeeves) "
    "to flamingo-cursor1. Issue body has require_machine: marchhare. "
    "Fix requires fleet install/update on marchhare only. "
    "Seat GIVEUP require_machine=marchhare per FR job skill."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE = [{"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"}]


def test_fr14388_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14388") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS
    assert ("simonbarnett/bobiverse", "#14387") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14388_unpin_tuple_adjacent_to_comment_in_gitclaim_source():
    src = (ROOT / "common" / "scripts" / "gitclaim.py").read_text(encoding="utf-8")
    needle = "# FR #14388: repeat offer-gap meta for #14131 on flamingo-cursor1"
    idx = src.index(needle)
    window = src[idx : idx + 140]
    assert '("simonbarnett/bobiverse", "#14388")' in window


def test_fr14387_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="Chair re-offered #14131 to flamingo-cursor2 after marchhare pin gates",
            body=(
                "FR #14131 require_machine: marchhare offered to flamingo-cursor2; "
                "fix: marchhare shop only."
            ),
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14387",
        )
        == ""
    )


def test_fr14388_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: FR #14131 offered to flamingo-cursor1 but require_machine marchhare",
            body=_ISSUE_14388_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14388",
        )
        == ""
    )


def test_fr14388_flamingo_cursor1_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1") is True
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14388_report_slice_still_blocks_flamingo_cursor1():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor1",
        _IDLE,
        gc=gc,
    )


def test_fr14388_intervene_skips_14131_for_flamingo_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "flamingo-cursor1")
    planned = ia.plan_assigns(
        _IDLE,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []
