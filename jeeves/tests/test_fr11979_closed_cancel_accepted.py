# -*- coding: utf-8 -*-
"""FR #11979: closed sticky accepted -> one CANCEL then drop; no offer block loop."""
from __future__ import annotations

import importlib
import sys
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")
import bobreport  # noqa: E402

REPO = "SimonBarnett/bobiverse"
NICK = "flamingo-cloud2"
CLOSED_ID = "#11855"


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "chair"
    h.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(h),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return h


def _closed_acc(**extra) -> dict:
    row = {
        "task": "FR",
        "repo": REPO,
        "id": CLOSED_ID,
        "title": "closed sticky",
        "state": "closed",
        "nick": NICK,
        "accepted_by": NICK,
        "channel": "#flamingo",
        "cancel_pending": True,
        "cancel_notified": True,
        "seq": 1,
    }
    row.update(extra)
    return row


def test_drop_closed_cancel_notified_moves_to_done(tmp_path: Path):
    home = _home(tmp_path)
    doc = {"accepted": [_closed_acc()], "unaccepted": [], "done": []}
    clear_calls = []

    def fake_clear(h, seat, only_if_work_contains=None):
        clear_calls.append((seat, only_if_work_contains))
        return mock.Mock(ok=True)

    with mock.patch.object(gitclaim.bobreport, "clear_seat_doing", fake_clear):
        n = gitclaim.drop_closed_cancel_notified_accepted(doc, home=home)
    assert n == 1
    assert doc["accepted"] == []
    done = doc["done"][0]
    assert done["result"] == "CLOSED"
    assert done.get("done_by") == NICK
    assert "nick" not in done
    assert clear_calls == [(NICK, "11855")]


def test_seat_open_free_after_closed_cancel_notified(tmp_path: Path, monkeypatch):
    home = _home(tmp_path)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    next_fr = {
        "repo": REPO,
        "task": "FR",
        "id": "#11979",
        "title": "next",
        "line": f"FR {REPO}#11979",
        "seq": 2,
        "state": "open",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [next_fr],
            "accepted": [_closed_acc()],
            "done": [],
            "workers": {NICK: {"last_seen": 9e12}},
        },
    )
    now = time.time()
    assert gitclaim.seat_open_job(home, NICK, now=now) == ""
    doc = gitclaim.load_queue(home)
    assert doc["accepted"] == []
    assert any(r.get("id") == CLOSED_ID for r in doc.get("done") or [])


def test_enqueue_cancel_rate_limited_without_notify(tmp_path: Path):
    home = _home(tmp_path)
    row = _closed_acc(cancel_notified=False, cancel_enqueue_ts=time.time())
    calls = []

    def fake_enqueue(h, line, channel):
        calls.append((line, channel))
        return True

    with mock.patch.object(
        gitclaim.bobreport, "enqueue_chair_fleet_privmsg", fake_enqueue
    ):
        assert gitclaim.enqueue_seat_cancel(home, row) is False
    assert calls == []


def test_reconcile_purge_single_cancel_then_drop(tmp_path: Path):
    home = _home(tmp_path)
    row = _closed_acc(cancel_notified=False, cancel_pending=False)
    doc = {"accepted": [row], "unaccepted": [], "done": []}
    lines = []

    def fake_enqueue(h, line, channel):
        lines.append(line)
        return True

    with mock.patch.object(
        gitclaim.bobreport, "enqueue_chair_fleet_privmsg", fake_enqueue
    ):
        gitclaim._purge_closed_fr_accepted(doc, home=home)
        assert row.get("cancel_notified") is True
        assert len(lines) == 1
        n = gitclaim._purge_closed_fr_accepted(doc, home=home)
        assert len(lines) == 1  # rate-limited / idempotent: no second CANCEL
    assert doc["accepted"] == []
    assert any(r.get("id") == CLOSED_ID for r in doc.get("done") or [])
    assert n >= 1