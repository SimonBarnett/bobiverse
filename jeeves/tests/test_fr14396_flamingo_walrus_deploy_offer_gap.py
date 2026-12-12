"""FR #14396: #14359 walrus deploy must stay off flamingo-cursor1 after hard-pin on main."""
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

TITLE_14359 = (
    "regression: walrus .jeeves outbox.pos still 0 after ircJeeves restart (#14342 tip not live)"
)
BODY_14359 = (
    "walrus ircJeeves RUNNING after restart. "
    "Outbox path Administrator `.jeeves\\outbox.txt`. "
    "Install tip with #14344 outbox stall watch."
)

_ISSUE_14396_TITLE = (
    "offer-gap: FR #14359 walrus hard-pin still offered flamingo-cursor1"
)
_ISSUE_14396_BODY = (
    "What: FR #14359 acceptance is live walrus ircJeeves tip deploy + Administrator "
    ".jeeves outbox.txt.pos proof (hard-pin #14361 / PR #14363). Code on main via PR #14344. "
    "Where: Jeeves chair assigned flamingo-cursor1 again (tick86/assign). "
    "Evidence: issue #14359 owner comments + seat prompt; sibling PR #14384 merged for sticky "
    "offered_to vs pin. Fix: chair must not offer walrus deploy FRs to non-walrus shops."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14359",
    "task": "FR",
    "title": TITLE_14359,
}

_IDLE_FL = [{"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"}]


def _row_stale_any() -> dict:
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14359",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14359",
        "title": TITLE_14359,
        "body": gitclaim._body_for_queue(BODY_14359),
        "labels": ["feature-request"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14396_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14396") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14396_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14396_TITLE,
            body=_ISSUE_14396_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14396",
        )
        == ""
    )


def test_fr14396_stale_any_row_blocked_for_flamingo_cursor1():
    row = _row_stale_any()
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True


def test_fr14396_report_fields_block_flamingo_without_explicit_pin():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor1",
        _IDLE_FL,
        gc=gc,
    )


def test_fr14396_intervene_skips_14359_for_flamingo_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_FL),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "flamingo-cursor1")
    planned = ia.plan_assigns(
        _IDLE_FL,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []


def test_fr14396_offer_focus_skips_flamingo_stale_any(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    doc["machines"]["walrus"] = bobreport._empty_machine("walrus")
    doc["machines"]["walrus"]["worker_list"] = [
        {
            "nick": "walrus-1",
            "state": "idle",
            "work": "",
            "updated": "2026-12-11T23:00:00Z",
        }
    ]
    doc["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    doc["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": "flamingo-cursor1",
            "state": "idle",
            "work": "",
            "updated": "2026-12-11T23:00:00Z",
        }
    ]
    bobreport.save_digest(home, doc)
    row = _row_stale_any()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _open = lambda *_a, **_k: True  # noqa: E731
    st_fl, job_fl = gitclaim.offer_focus_top(
        home, "flamingo-cursor1", "#flamingo", issue_open=_open
    )
    assert st_fl == "empty"
    assert job_fl is None

    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"


def test_fr14396_sticky_offered_to_flamingo_cursor1_clears_for_walrus(tmp_path, monkeypatch):
    """FR #14396: tick86 class — sticky offered_to=flamingo-cursor1 must not block walrus."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    for mid in ("walrus", "flamingo"):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": f"{mid}-1" if mid == "walrus" else "flamingo-cursor1",
                "state": "idle",
                "work": "",
                "updated": "2026-12-12T02:00:00Z",
            }
        ]
    bobreport.save_digest(home, doc)
    row = _row_stale_any()
    row["offered_to"] = "flamingo-cursor1"
    row["offered_ts"] = "2026-12-12T02:20:00+00:00"
    row["offered_channel"] = "#flamingo"
    gitclaim._stamp_require_machine(row)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _open = lambda *_a, **_k: True  # noqa: E731
    st_fl, job_fl = gitclaim.offer_focus_top(
        home, "flamingo-cursor1", "#flamingo", issue_open=_open
    )
    assert st_fl == "empty"
    assert job_fl is None

    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"


def test_fr14396_assign_row_refuses_flamingo_stale_any(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    row = _row_stale_any()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, detail = gitclaim.assign_row(
        home,
        "flamingo-cursor1",
        "SimonBarnett/bobiverse",
        "FR",
        "14359",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()