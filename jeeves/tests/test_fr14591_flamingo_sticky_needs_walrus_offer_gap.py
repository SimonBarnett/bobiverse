"""FR #14591: #14359 needs-walrus sticky re-offer must stay off flamingo-cursor2."""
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

_ISSUE_14591_TITLE = (
    "offer-gap: FR #14359 sticky re-offer to flamingo-cursor2 despite needs-walrus"
)
_ISSUE_14591_BODY = (
    "what: FR #14359 labeled needs-walrus; chair still offered to flamingo-cursor2. "
    "where: shop queue sticky offered_to vs hard-pin. "
    "fix: honor require_machine=walrus before offer; clear sticky when pin mismatches seat."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14359",
    "task": "FR",
    "title": TITLE_14359,
}

_IDLE_FLAMINGO = [{"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"}]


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


def test_fr14591_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14591") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14591_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14591_TITLE,
            body=_ISSUE_14591_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14591",
        )
        == ""
    )


def test_fr14591_needs_walrus_row_blocked_for_flamingo_cursor2():
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"


def test_fr14591_report_fields_block_flamingo_without_explicit_pin():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor2",
        _IDLE_FLAMINGO,
        gc=gc,
    )


def test_fr14591_intervene_skips_14359_for_flamingo_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_FLAMINGO),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "flamingo-cursor2")
    assert ia.plan_assigns(_IDLE_FLAMINGO, [dict(_MINIMAL_REPORT_ROW)], offerable_fn=fn) == []


def test_fr14591_clear_require_machine_sticky_clears_flamingo_pin(tmp_path):
    doc = {
        "v": 1,
        "unaccepted": [_row_stale_any_needs_walrus_label()],
        "accepted": [],
        "done": [],
    }
    row = doc["unaccepted"][0]
    row["offered_to"] = "flamingo-cursor2"
    row["offered_ts"] = "2026-12-13T19:48:00+00:00"
    assert gitclaim.clear_require_machine_sticky_offers(doc, tmp_path)
    assert not row.get("offered_to")


def test_fr14591_offer_focus_skips_flamingo_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("flamingo", "flamingo-cursor2")):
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
    st_fl, job_fl = gitclaim.offer_focus_top(
        home, "flamingo-cursor2", "#flamingo", issue_open=_open
    )
    assert st_fl == "empty"
    assert job_fl is None

    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"


def test_fr14591_sticky_offered_to_flamingo_clears_for_walrus(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "flamingo"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("flamingo", "flamingo-cursor2")):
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
    row["offered_to"] = "flamingo-cursor2"
    row["offered_ts"] = "2026-12-13T19:38:00+00:00"
    row["offered_channel"] = "#flamingo"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _open = lambda *_a, **_k: True  # noqa: E731
    st_w, job_w = gitclaim.offer_focus_top(home, "walrus-1", "#walrus", issue_open=_open)
    assert st_w == "ok"
    assert job_w is not None
    assert str(job_w.get("id") or "").lstrip("#") == "14359"
    saved = gitclaim.load_queue(home)
    pinned = str((saved.get("unaccepted") or [{}])[0].get("offered_to") or "").strip()
    assert pinned == "walrus-1"


def test_fr14591_assign_row_refuses_flamingo_needs_walrus_label(tmp_path, monkeypatch):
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
        "flamingo-cursor2",
        "SimonBarnett/bobiverse",
        "FR",
        "14359",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()