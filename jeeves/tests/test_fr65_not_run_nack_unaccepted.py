# -*- coding: utf-8 -*-
"""jeeves-mcp FR #65: cloud ear not-run NACK must stamp giveup_seats on unaccepted row."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import shop_listen

REPO = "SimonBarnett/jeeves-mcp"
SEAT = "marchhare-cloud1"
JOB = 35


def _home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {"nick": SEAT, "state": "idle"},
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def _row(**kw):
    r = {
        "repo": REPO,
        "task": "FR",
        "id": f"#{JOB}",
        "line": f"FR {REPO}#{JOB}",
        "url": f"https://github.com/{REPO}/issues/{JOB}",
        "title": "not-run loop",
        "giveup_count": 0,
        "offered_to": SEAT,
    }
    r.update(kw)
    return r


def test_is_not_run_nack_reason():
    assert gitclaim.is_not_run_nack_reason("not-run")
    assert gitclaim.is_not_run_nack_reason("not_run")
    assert not gitclaim.is_not_run_nack_reason("busy")
    assert not gitclaim.is_not_run_nack_reason("no_pr")


def test_preack_not_run_nack_stamps_giveup_seats(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row()], "accepted": [], "done": []},
    )
    result = shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT,
        channel="#marchhare",
        body=f"NACK FR {REPO}#{JOB} not-run",
        post_fn=lambda _p: 204,
    )
    assert result.get("handled")
    assert result.get("status") == "missing"
    assert result.get("not_run_nack") is True
    row = gitclaim.load_unaccepted(home)[0]
    assert SEAT.lower() in str(row.get("giveup_seats") or "").lower()
    assert not row.get("offered_to")
    assert int(row.get("giveup_count") or 0) == 0
    assert not row.get("needs_human")
    assert gitclaim.nick_in_giveup_seats(row, SEAT)
    assert gitclaim.row_gave_up_by(row, SEAT)


def test_giveup_missing_records_irc_speaker_on_unaccepted(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row()], "accepted": [], "done": []},
    )
    result = shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT,
        channel="#marchhare",
        body=f"GIVEUP FR {REPO}#{JOB} no_pr",
        post_fn=lambda _p: 204,
    )
    assert result.get("status") == "missing"
    assert result.get("giveup_unaccepted") is True
    row = gitclaim.load_unaccepted(home)[0]
    assert SEAT.lower() in str(row.get("giveup_seats") or "").lower()