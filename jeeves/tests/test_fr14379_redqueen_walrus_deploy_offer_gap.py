"""FR #14379: #14359 walrus deploy must stay off redqueen-cursor1 after hard-pin on main."""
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

_ISSUE_14379_BODY = (
    "Where: chair assign to redqueen-cursor1 for SimonBarnett/bobiverse#14359 after "
    "PR #14363 merged hard-pin #14359->walrus in gitclaim.py. "
    "Fix: offer_focus/shop should refuse non-walrus seats once pin is on main."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14359",
    "task": "FR",
    "title": TITLE_14359,
}

_IDLE_RQ = [{"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"}]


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


def test_fr14379_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14379") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14379_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: FR #14359 offered redqueen-cursor1 after walrus hard-pin",
            body=_ISSUE_14379_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14379",
        )
        == ""
    )


def test_fr14379_stale_any_row_blocked_for_redqueen_cursor1():
    row = _row_stale_any()
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor1") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is True


def test_fr14379_report_fields_block_redqueen_without_explicit_pin():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor1",
        _IDLE_RQ,
        gc=gc,
    )


def test_fr14379_intervene_skips_14359_for_redqueen_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_RQ),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "redqueen-cursor1")
    planned = ia.plan_assigns(
        _IDLE_RQ,
        [dict(_MINIMAL_REPORT_ROW)],
        offerable_fn=fn,
    )
    assert planned == []


def test_fr14379_offer_focus_skips_redqueen_stale_any_without_pre_stamp(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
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
    doc["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    doc["machines"]["redqueen"]["worker_list"] = [
        {
            "nick": "redqueen-cursor1",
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
    st_rq, job_rq = gitclaim.offer_focus_top(
        home, "redqueen-cursor1", "#redqueen", issue_open=_open
    )
    assert st_rq == "empty"
    assert job_rq is None

    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"


def test_fr14379_assign_row_refuses_redqueen_stale_any(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
    row = _row_stale_any()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, detail = gitclaim.assign_row(
        home,
        "redqueen-cursor1",
        "SimonBarnett/bobiverse",
        "FR",
        "14359",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()