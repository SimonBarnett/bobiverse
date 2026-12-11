"""FR #14381: offer-gap — #14131 install_provenance_lag must stay off flamingo cloud seats."""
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

_ISSUE_14381_BODY = (
    "what: install_provenance_lag fleet jeeves update on marchhare "
    "(require_machine: marchhare in issue body/title); "
    "where: SimonBarnett/bobiverse#14131 assigned to flamingo-cursor1 on machine flamingo; "
    "evidence: issue body Fix says Do not install from a non-target cloud seat; "
    "seat hostname flamingo; "
    "fix: chair should offer #14131 only to marchhare shop or spawn marchhare install seat"
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE = [{"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"}]


def test_fr14381_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14381") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14381_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="chair offered marchhare-pinned FR #14131 to flamingo-cursor1",
            body=_ISSUE_14381_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14381",
        )
        == ""
    )


def test_fr14381_flamingo_cursor1_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14381_report_slice_still_blocks_flamingo_cursor1():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor1",
        _IDLE,
        gc=gc,
    )
