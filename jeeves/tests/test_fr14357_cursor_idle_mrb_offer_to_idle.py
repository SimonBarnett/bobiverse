# -*- coding: utf-8 -*-
"""FR #14357: offer_to_idle feeds mergeable MRBs to idle Cursor seats when NAMES cache lags."""

from __future__ import annotations

import time
from pathlib import Path

import bobreport
import gitclaim
import registered_machines as rm

from digest_shop_seed import stamp_shop_irc_nicks


def _home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return home


def _mrb_row():
    return {
        "repo": "SimonBarnett/plan-mcp",
        "task": "MRB",
        "id": "#322",
        "seq": 1,
        "ts": "2026-12-11T22:00:00Z",
        "line": "MRB SimonBarnett/plan-mcp#322",
        "url": "https://github.com/SimonBarnett/plan-mcp/pull/322",
        "title": "harvest lesson tip",
        "labels": ["harvest-lesson"],
        "mergeable": True,
        "mergeable_state": "clean",
    }


def test_seat_shop_member_snapshot_unions_cursor_when_cache_stale(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "worker_list": [
            {"nick": "flamingo-cursor1", "state": "idle", "work": ""},
            {"nick": "flamingo-cursor2", "state": "idle", "work": ""},
            {"nick": "flamingo-17068", "state": "idle", "work": ""},
        ],
        "shop_irc_nicks": ["flamingo-cursor1", "flamingo-cursor2"],
    }
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    monkeypatch.setattr(
        "chan_workers.remembered_shop_irc_nicks",
        lambda _h, _m: {"flamingo-17068"},
    )
    nicks, _src = gitclaim.seat_shop_member_snapshot(home, "flamingo-cursor1")
    assert nicks is not None
    assert "flamingo-cursor1" in nicks
    assert gitclaim.seat_shop_nick_absent(home, "flamingo-cursor1") is False


def test_offer_to_idle_push_mergeable_mrb_to_cursor(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    doc["machines"]["flamingo"]["online"] = True
    doc["machines"]["flamingo"]["worker_list"] = [
        {"nick": "flamingo-cursor1", "state": "idle", "work": "", "updated": "2026-12-11T22:00:00Z"},
    ]
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    monkeypatch.setattr(
        "chan_workers.remembered_shop_irc_nicks",
        lambda _h, _m: {"flamingo-17068"},
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_mrb_row()], "accepted": [], "done": []},
    )
    said: list[tuple[str, str]] = []
    n = gitclaim.offer_to_idle_seats(
        home,
        say=lambda ch, t: said.append((ch, t)) or True,
        now=20_000.0,
    )
    assert n == 1
    assert said
    _ch, line = said[0]
    assert "flamingo-cursor1" in line
    assert "MRB SimonBarnett/plan-mcp#322" in line


def test_offer_to_idle_reaches_cursor_after_stale_pin(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = _mrb_row()
    row["offered_to"] = "flamingo-cursor2"
    row["offered_ts"] = "2020-01-01T00:00:00Z"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    doc = bobreport.empty_digest()
    ent = doc["machines"].setdefault("flamingo", bobreport._empty_machine("flamingo"))
    ent["online"] = True
    ent["worker_list"] = [
        {"nick": "flamingo-cursor1", "state": "idle", "work": "", "updated": "2026-12-11T22:00:00Z"},
    ]
    stamp_shop_irc_nicks(ent)
    bobreport.save_digest(home, doc)
    monkeypatch.setattr(
        "chan_workers.remembered_shop_irc_nicks",
        lambda _h, _m: {"flamingo-cursor1"},
    )
    said: list[tuple[str, str]] = []
    n = gitclaim.offer_to_idle_seats(
        home,
        say=lambda ch, t: said.append((ch, t)) or True,
        now=20_000.0,
    )
    assert n == 1
    assert any("flamingo-cursor1" in line and "#322" in line for _ch, line in said)