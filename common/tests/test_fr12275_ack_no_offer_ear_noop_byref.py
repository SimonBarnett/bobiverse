# -*- coding: utf-8 -*-
"""FR #12275: ear ACK noop; chair ACK falls back to accept_job_by_ref."""
from __future__ import annotations

import time
from types import SimpleNamespace

import bobreport
import gitclaim
import irc_agent
import registered_machines as rm


MH = "flamingo"
SEAT = "flamingo-cloud2"


class FakeClient:
    def __init__(self, home, *, chair: bool):
        self.args = SimpleNamespace(chair=chair)
        self.home = home
        self.original_nick = "Bob-flamingo" if not chair else "Jeeves"
        self.live_nick = self.original_nick
        self.sent, self.said, self.logs = [], [], []
        self._joined = {f"#{MH}", "#bobiverse"}

    def _digest_home(self):
        return self.home

    def _git_say(self, target, text):
        self.said.append((target, text))

    def _joined_channel(self, target):
        return bobreport.normalize_channel(target).lower() in self._joined

    def _workers(self):
        class W:
            def on_ack(self, *a, **k):
                return None

            def on_bored(self, *a, **k):
                return None

            def on_done(self, *a, **k):
                return None

        return W()

    _git_ack = irc_agent.Client._git_ack
    _maybe_git_claim = irc_agent.Client._maybe_git_claim
    _git_bored = irc_agent.Client._git_bored
    _bored_bookkeeping = irc_agent.Client._bored_bookkeeping
    _git_accept = irc_agent.Client._git_accept


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", f"#{MH}"])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return tmp_path


def test_ear_ack_is_noop_does_not_accept_local_queue(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    offer = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#12275",
        "seq": 1,
        "line": "FR SimonBarnett/bobiverse#12275",
        "title": "ack no offer",
        "offered_to": SEAT,
        "offered_channel": f"#{MH}",
        "offered_ts": "2026-12-02T18:00:00Z",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [offer], "accepted": [], "done": []},
    )
    ear = FakeClient(home, chair=False)
    monkeypatch.setattr(irc_agent, "info", lambda m: ear.logs.append(m))
    monkeypatch.setattr(irc_agent.bobtalk, "is_fleet_bob_nick", lambda n: True)

    handled = ear._maybe_git_claim(
        SEAT, f"#{MH}", "ACK FR SimonBarnett/bobiverse#12275 title"
    )
    assert handled is True
    assert any("ack ear-noop" in m for m in ear.logs)
    doc = gitclaim.load_queue(home)
    assert len(doc.get("accepted") or []) == 0
    assert any(str(r.get("id")) == "#12275" for r in doc.get("unaccepted") or [])


def test_chair_ack_byref_when_offered_to_cleared(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    # offered_to cleared (race) but row still unaccepted — accept_offered empty.
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#12228",
        "seq": 1,
        "line": "FR SimonBarnett/bobiverse#12228",
        "title": "reap silent",
        "offered_to": "",
        "offered_channel": "",
        "offered_ts": "",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    chair = FakeClient(home, chair=True)
    monkeypatch.setattr(irc_agent, "info", lambda m: chair.logs.append(m))

    chair._git_ack(
        SEAT,
        f"#{MH}",
        time.time(),
        body="ACK FR SimonBarnett/bobiverse#12228 reap silent",
    )
    assert any("git-claim ack accepted" in m for m in chair.logs), chair.logs
    doc = gitclaim.load_queue(home)
    assert any(str(r.get("id")) == "#12228" for r in doc.get("accepted") or [])
