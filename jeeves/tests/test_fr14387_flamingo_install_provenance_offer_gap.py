"""FR #14387: repeat offer-gap — #14131 install_provenance_lag stays marchhare-only."""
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

_ISSUE_14387_BODY = (
    "What: FR SimonBarnett/bobiverse#14131 (require_machine: marchhare, fleet jeeves install "
    "on marchhare) offered again to flamingo-cursor2 in prompt.txt after Tick86 note that "
    "flamingo-cursor2 should take #14359. Where: chair offer / gitclaim routing; merged gates "
    "fr-14241/fr-14252. Evidence: issue comment Tick86; prior flamingo-cursor1 GIVEUP; seat "
    "flamingo-cursor2 vs pin marchhare. Fix: ensure install_provenance_lag marchhare FRs only "
    "enqueue to marchhare shop; unpin wrong-machine offer-gap if needed."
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


def test_fr14387_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14387") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14387_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="Chair re-offered #14131 to flamingo-cursor2 after marchhare pin gates",
            body=_ISSUE_14387_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14387",
        )
        == ""
    )


def test_fr14387_flamingo_cursor2_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14387_report_slice_blocks_flamingo_cursor2():
    gc = idle_seats._ensure_gitclaim()
    for nick in ("flamingo-cursor1", "flamingo-cursor2"):
        assert not idle_seats.row_offerable_from_report_fields(
            dict(_MINIMAL_REPORT_ROW),
            nick,
            _IDLE_FLAMINGO,
            gc=gc,
        )


def test_fr14387_intervene_skips_14131_for_flamingo_cursor2_on_report_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_FLAMINGO),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "flamingo-cursor2")
    planned = ia.plan_assigns(
        _IDLE_FLAMINGO,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []


def test_fr14387_clear_wrong_shop_sticky_for_14131():
    """FR #14383: pre-pin flamingo-cursor2 must clear after require_machine heal."""
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": gitclaim._body_for_queue(_ISSUE_14131_BODY),
        "labels": ["feature-request"],
        "offered_to": "flamingo-cursor2",
        "offered_ts": "2026-12-11T23:48:00+00:00",
        "offered_channel": "#flamingo",
    }
    doc = {"unaccepted": [row], "accepted": []}
    assert gitclaim.clear_require_machine_sticky_offers(doc, None) is True
    assert not row.get("offered_to")