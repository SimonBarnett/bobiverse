# -*- coding: utf-8 -*-
"""MRB #11288 / FR #211: git-claim accept_offered ACK must not PRIVMSG the shop."""
from __future__ import annotations

import time
from types import SimpleNamespace

import bobreport
import gitclaim
import irc_agent
import registered_machines as rm


MH = "flamingo"
SEAT = "flamingo-cloud2"


class FakeChair:
    def __init__(self, home):
        self.args = SimpleNamespace(chair=True)
        self.home = home
        self.live_nick = "Jeeves"
        self.sent, self.said, self.logs = [], [], []

    def _digest_home(self):
        return self.home

    def _git_say(self, target, text):
        self.said.append((target, text))

    _workers = irc_agent.Client._workers
    _git_ack = irc_agent.Client._git_ack


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", f"#{MH}"])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return tmp_path


def test_git_ack_silent_on_accept_offered(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    offer = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#11288",
        "seq": 1,
        "line": "MRB SimonBarnett/bobiverse#11288",
        "title": "Do not reply in the shop when a seat ACKs",
        "offered_to": SEAT,
        "offered_channel": f"#{MH}",
        "offered_ts": "2026-12-01T12:00:00Z",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [offer], "accepted": [], "done": []},
    )
    chair = FakeChair(home)
    monkeypatch.setattr(irc_agent, "info", lambda m: chair.logs.append(m))

    chair._git_ack(SEAT, f"#{MH}", time.time())

    assert chair.said == [], f"git-claim ACK must not shop-reply (FR #211); got {chair.said!r}"
    assert any("git-claim ack accepted" in m for m in chair.logs)
    doc = gitclaim.load_queue(home)
    assert any(str(r.get("nick") or "").lower() == SEAT for r in doc.get("accepted") or [])