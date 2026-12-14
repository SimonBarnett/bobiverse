"""FR #14587: #14359 needs-walrus label must stay off redqueen cloud seats."""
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

_ISSUE_14587_TITLE = "offer-gap: FR #14359 needs-walrus offered to redqueen-cursor1"
_ISSUE_14587_BODY = (
    "Where: chair assign to redqueen-cursor1 cloud seat. "
    "Evidence: issue 14359 labels include needs-walrus. "
    "Fix: offer only to walrus Jeeves/ops or strip needs-walrus for code-only follow-ups."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14359",
    "task": "FR",
    "title": TITLE_14359,
}

_IDLE_RQ = [{"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"}]


def _row_stale_any_needs_walrus_label() -> dict:
    """Queue row before resync refreshed pins — label present, stale require_machine=any."""
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14359",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14359",
        "title": TITLE_14359,
        "body": gitclaim._body_for_queue(BODY_14359),
        "labels": ["feature-request", "via-intake", "needs-walrus"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14587_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14587") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14587_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14587_TITLE,
            body=_ISSUE_14587_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14587",
        )
        == ""
    )


def test_fr14587_needs_walrus_label_row_blocked_for_redqueen():
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor1") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"


def test_fr14587_report_fields_block_redqueen_without_explicit_pin():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor1",
        _IDLE_RQ,
        gc=gc,
    )


def test_fr14587_intervene_skips_14359_for_redqueen_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_RQ),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "redqueen-cursor1")
    assert ia.plan_assigns(_IDLE_RQ, [dict(_MINIMAL_REPORT_ROW)], offerable_fn=fn) == []


def test_fr14587_clear_require_machine_sticky_clears_redqueen_pin(tmp_path):
    doc = {
        "v": 1,
        "unaccepted": [_row_stale_any_needs_walrus_label()],
        "accepted": [],
        "done": [],
    }
    row = doc["unaccepted"][0]
    row["offered_to"] = "redqueen-cursor1"
    row["offered_ts"] = "2026-12-13T19:39:00+00:00"
    assert gitclaim.clear_require_machine_sticky_offers(doc, tmp_path)
    assert not row.get("offered_to")


def test_fr14587_offer_focus_skips_redqueen_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("redqueen", "redqueen-cursor1")):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": nick,
                "state": "idle",
                "work": "",
                "updated": "2026-12-13T19:00:00Z",
            }
        ]
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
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


def test_fr14587_sticky_offered_to_redqueen_clears_for_walrus(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("redqueen", "redqueen-cursor1")):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": nick,
                "state": "idle",
                "work": "",
                "updated": "2026-12-13T19:00:00Z",
            }
        ]
    bobreport.save_digest(home, doc)
    row = _row_stale_any_needs_walrus_label()
    row["offered_to"] = "redqueen-cursor1"
    row["offered_ts"] = "2026-12-13T19:38:00+00:00"
    row["offered_channel"] = "#redqueen"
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


def test_fr14587_assign_row_refuses_redqueen_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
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
        "redqueen-cursor1",
        "SimonBarnett/bobiverse",
        "FR",
        "14359",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()