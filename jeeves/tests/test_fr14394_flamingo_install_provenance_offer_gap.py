"""FR #14394: chair re-offers #14131 install_provenance_lag to flamingo cloud seats."""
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

_ISSUE_14394_TITLE = (
    "Chair re-offers marchhare jeeves provenance FR #14131 to flamingo cloud seats"
)

_ISSUE_14394_BODY = (
    "What: install_provenance_lag chair FR bobiverse#14131 (title/body marchhare fleet "
    "jeeves update) keeps offered to flamingo-cursor1 after ircJeeves restart; seat "
    "GIVEUPs repeatedly. Where: issue #14131 has no needs-marchhare label; "
    "infer_require_machine empty on bobiverse per FR #9637 so offer gate does not "
    "exclude non-marchhare shops. Evidence: issue comments Tick86/Tick92; outbox GIVEUP "
    "lines for #14131 on flamingo-cursor1; assign prompt require_machine in body ignored "
    "for pin. Fix: chair auto-file (#14056) should stamp needs-marchhare (or equivalent "
    "queue require_machine) on per-machine provenance lag FRs so only marchhare seats "
    "get offers; or dequeue from generic idle FR pool."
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


def test_fr14394_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14394") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14394_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14394_TITLE,
            body=_ISSUE_14394_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14394",
        )
        == ""
    )
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title=_ISSUE_14394_TITLE,
            body=_ISSUE_14394_BODY,
        )
        == ""
    )


def test_fr14394_flamingo_cloud_seats_blocked_for_14131_after_stamp():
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


def test_fr14394_report_slice_blocks_both_flamingo_cursors():
    gc = idle_seats._ensure_gitclaim()
    for nick in ("flamingo-cursor1", "flamingo-cursor2"):
        assert not idle_seats.row_offerable_from_report_fields(
            dict(_MINIMAL_REPORT_ROW),
            nick,
            _IDLE_FLAMINGO,
            gc=gc,
        )


def test_fr14394_intervene_skips_14131_for_flamingo_on_report_row():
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


def test_fr14394_clear_wrong_shop_sticky_after_chair_restart_class():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": gitclaim._body_for_queue(_ISSUE_14131_BODY),
        "labels": ["feature-request"],
        "offered_to": "flamingo-cursor1",
        "offered_ts": "2026-12-12T01:38:05+00:00",
        "offered_channel": "#flamingo",
    }
    doc = {"unaccepted": [row], "accepted": []}
    assert gitclaim.clear_require_machine_sticky_offers(doc, None) is True
    assert not row.get("offered_to")