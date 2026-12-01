"""Fresh !bored re-offers unfinished work and does not NAK."""
from __future__ import annotations

import time

import bobreport
import gitclaim
import registered_machines


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return tmp_path


def test_pending_offer_is_not_busy(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    now = time.time()
    gitclaim.note_worker_activity(home, "marchhare-1", now)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11024",
                    "offered_to": "marchhare-1",
                    "offered_ts": gitclaim._utc_now(),
                    "title": "unfinished",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    gate = gitclaim.bored_gate(home, "marchhare-1", "#marchhare", now)
    assert gate == "busy"
    doc = gitclaim._load_queue_unlocked(home)
    row = doc["unaccepted"][0]
    assert row.get("offered_to") == "marchhare-1"


def test_accepted_unfinished_returns_to_queue(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    now = time.time()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11026",
                    "nick": "marchhare-1",
                    "accepted_ts": gitclaim._utc_now(),
                    "title": "acked",
                }
            ],
            "done": [],
        },
    )
    gate = gitclaim.bored_gate(home, "marchhare-1", "#marchhare", now)
    assert gate == "reoffer"
    doc = gitclaim._load_queue_unlocked(home)
    assert doc["accepted"][0]["id"] == "#11026"
    assert doc["accepted"][0].get("nick") == "marchhare-1"


def test_irc_agent_never_nacks_bored():
    text = (
        __import__("pathlib").Path(__file__).resolve().parents[2]
        / "common"
        / "scripts"
        / "irc_agent.py"
    ).read_text(encoding="utf-8")
    start = text.index("def _git_bored")
    end = text.index("def _refresh_ledger")
    body = text[start:end]
    assert "format_bored_busy_nak" not in body
    assert "Never NAK !bored" in body
