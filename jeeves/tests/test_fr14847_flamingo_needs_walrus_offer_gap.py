"""FR #14847: #14842 needs-walrus disk_starvation install must stay off flamingo-cursor1."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobreport  # noqa: E402
import focus_ignore as fi  # noqa: E402
import gitclaim  # noqa: E402
import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402
import registered_machines  # noqa: E402
import shop_listen  # noqa: E402

TITLE_14842 = "FR: walrus Jeeves disk_starvation still missing merged 14840 FreeGB probe"
BODY_14842 = (
    "Depends-on: #14841\n"
    "Fix: sync/install the merged monitor script onto walrus Jeeves and flamingo bob monitor trees.\n"
    "needs-walrus\n"
    "require_machine: walrus\n"
)

_ISSUE_14847_TITLE = "offer-gap: walrus-pinned FR #14842 offered to flamingo-cursor1"
_ISSUE_14847_BODY = (
    "What: Jeeves assigned FR #14842 (labels needs-walrus, body require_machine: walrus) "
    "to flamingo-cursor1 cloud seat. Fix: chair should pin-offer to walrus/Jeeves agent."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14842",
    "task": "FR",
    "title": TITLE_14842,
}

_IDLE_FLAMINGO = [{"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"}]


def _row_stale_any_needs_walrus_label() -> dict:
    """Queue row before resync refreshed pins — label present, stale require_machine=any."""
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14842",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14842",
        "title": TITLE_14842,
        "body": gitclaim._body_for_queue(BODY_14842),
        "labels": ["feature-request", "via-intake", "needs-walrus"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14847_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14847") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14847_14842_in_require_machine_issue_pins():
    assert (
        gitclaim._REQUIRE_MACHINE_ISSUE_PINS[("simonbarnett/bobiverse", "#14842")]
        == "walrus"
    )


def test_fr14847_hard_pin_14842_walrus():
    assert (
        gitclaim.infer_require_machine(
            title=TITLE_14842,
            body=BODY_14842,
            labels=("feature-request", "needs-walrus"),
            repo="SimonBarnett/bobiverse",
            ident="#14842",
        )
        == "walrus"
    )


def test_fr14847_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14847_TITLE,
            body=_ISSUE_14847_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14847",
        )
        == ""
    )


def test_fr14847_needs_walrus_label_row_blocked_for_flamingo():
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"


def test_fr14847_report_fields_block_flamingo_without_labels_on_row():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor1",
        _IDLE_FLAMINGO,
        gc=gc,
    )


def test_fr14847_intervene_skips_14842_for_flamingo_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_FLAMINGO),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "flamingo-cursor1")
    assert ia.plan_assigns(_IDLE_FLAMINGO, [dict(_MINIMAL_REPORT_ROW)], offerable_fn=fn) == []


def test_fr14847_accept_job_by_ref_refuses_flamingo_cursor1(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="flamingo-cursor1",
        channel="#flamingo",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14842",
    )
    assert st == "refused"
    assert job is None


def test_fr14847_offer_focus_skips_flamingo_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("flamingo", "flamingo-cursor1")):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": nick,
                "state": "idle",
                "work": "",
                "updated": "2026-12-24T17:00:00Z",
            }
        ]
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _never = lambda *_a, **_k: False  # noqa: E731
    _open = lambda *_a, **_k: True  # noqa: E731
    st_fl, job_fl = gitclaim.offer_focus_top(
        home,
        "flamingo-cursor1",
        "#flamingo",
        issue_open=_open,
        is_pull=_never,
    )
    assert st_fl == "empty"
    assert job_fl is None


def test_fr14847_assign_row_refuses_flamingo_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_row_stale_any_needs_walrus_label()],
            "accepted": [],
            "done": [],
        },
    )
    st, detail = gitclaim.assign_row(
        home,
        "flamingo-cursor1",
        "SimonBarnett/bobiverse",
        "FR",
        "14842",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()