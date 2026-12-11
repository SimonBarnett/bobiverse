"""FR #14343: live-report intervene must block #14131 for redqueen cloud seats."""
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

_ISSUE_14343_BODY = (
    "Chair offered FR SimonBarnett/bobiverse#14131 (require_machine: marchhare; "
    "fleet jeeves install on marchhare) to redqueen-cursor1 cloud seat. "
    "Seat GIVEUP require_machine=marchhare per FR #6229 / install_provenance_lag chair template."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE = [{"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"}]


def test_fr14343_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14343") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14343_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="FR #14131 offered to redqueen (needs marchhare)",
            body=_ISSUE_14343_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14343",
        )
        == ""
    )


def test_fr14343_report_fields_block_redqueen_without_explicit_pin():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor1",
        _IDLE,
        gc=gc,
    )
    assert idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "marchhare-cloud1",
        [{"machine": "marchhare", "nick": "marchhare-cloud1", "state": "idle"}],
        gc=gc,
    )


def test_fr14343_intervene_skips_14131_for_redqueen_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "redqueen-cursor1")
    planned = ia.plan_assigns(
        _IDLE,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []