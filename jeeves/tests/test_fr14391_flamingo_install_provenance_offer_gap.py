"""FR #14391: chair re-offers #14131 install_provenance_lag — stay off flamingo cloud seats."""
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

_ISSUE_14391_BODY = (
    "What: install_provenance_lag chair FR SimonBarnett/bobiverse#14131 (marchhare jeeves "
    "behind tip) keeps offered to flamingo-cursor1 after ircJeeves restart. Where: chair "
    "offer / row_require_machine vs bob_fr14056_install_provenance_lag_chair marker. "
    "Evidence: flamingo-cursor1/cursor2 GIVEUP blocked non-target cloud seat. "
    "Fix: route install_provenance_lag marchhare FRs to marchhare shop only; unpin offer-gap."
)

_ISSUE_14131_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## What\n"
    "install_provenance_lag EXIT 1. jeeves on marchhare is behind origin/main.\n\n"
    "## Where\n"
    "Check install_provenance_lag (FR #10551). Machine marchhare. Product jeeves.\n\n"
    "## Evidence\n"
    "fingerprint install_sha_behind_tip:marchhare:51.\n\n"
    "## Fix\n"
    "Fleet install/update of jeeves on marchhare to tip. "
    "Do not install from a non-target cloud seat.\n"
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_FLAMINGO = [
    {"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"},
    {"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"},
]


def test_fr14391_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14391") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14391_offer_gap_receipt_unpinned():
    title = "chair re-offers #14131 marchhare install FR to flamingo cloud seat"
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14391_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14391",
        )
        == ""
    )
    assert gitclaim.infer_bobiverse_install_provenance_machine(title=title, body=_ISSUE_14391_BODY) == ""


def test_fr14391_flamingo_cloud_seats_blocked_for_14131_after_stamp():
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
    for nick in ("flamingo-cursor1", "flamingo-cursor2"):
        assert gitclaim.row_blocked_for_machine(row, nick) is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14391_report_slice_blocks_both_flamingo_cursors():
    gc = idle_seats._ensure_gitclaim()
    for nick in ("flamingo-cursor1", "flamingo-cursor2"):
        assert not idle_seats.row_offerable_from_report_fields(
            dict(_MINIMAL_REPORT_ROW),
            nick,
            _IDLE_FLAMINGO,
            gc=gc,
        )


def test_fr14391_intervene_skips_14131_for_flamingo_on_report_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_FLAMINGO),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    for nick in ("flamingo-cursor1", "flamingo-cursor2"):
        assert not fn(dict(_MINIMAL_REPORT_ROW), nick)
    planned = ia.plan_assigns(
        _IDLE_FLAMINGO,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []


def test_fr14391_clear_wrong_shop_sticky_after_chair_restart_class():
    """Post-restart row may keep flamingo-cursor1 offered_to until require_machine heal."""
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": gitclaim._body_for_queue(_ISSUE_14131_BODY),
        "labels": ["feature-request"],
        "offered_to": "flamingo-cursor1",
        "offered_ts": "2026-12-12T00:40:00+00:00",
        "offered_channel": "#flamingo",
    }
    doc = {"unaccepted": [row], "accepted": []}
    assert gitclaim.clear_require_machine_sticky_offers(doc, None) is True
    assert not row.get("offered_to")