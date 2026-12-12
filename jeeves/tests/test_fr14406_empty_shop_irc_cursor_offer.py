# -*- coding: utf-8 -*-
"""FR #14406: offer_to_idle when digest shop_irc_nicks is empty but Cursor is idle."""

from __future__ import annotations

from pathlib import Path

import bobreport
import chan_workers
import gitclaim
import registered_machines as rm


def _home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    chan_workers.clear_remembered_shop_irc_nicks()
    return home


def _mrb_row():
    return {
        "repo": "SimonBarnett/plan-mcp",
        "task": "MRB",
        "id": "#322",
        "seq": 1,
        "ts": "2026-12-12T10:40:00Z",
        "line": "MRB SimonBarnett/plan-mcp#322",
        "url": "https://github.com/SimonBarnett/plan-mcp/pull/322",
        "title": "offer_to_idle regression",
        "labels": [],
        "mergeable": True,
        "mergeable_state": "clean",
    }


def test_seat_shop_snapshot_empty_irc_includes_idle_cursor(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "worker_list": [
            {"nick": "redqueen-cursor1", "state": "idle", "work": ""},
            {"nick": "redqueen-cursor2", "state": "idle", "work": ""},
            {"nick": "redqueen-cloud1", "state": "idle", "work": ""},
        ],
        "shop_irc_nicks": [],
        "shop_members_ts": "2026-12-12T10:40:00Z",
    }
    bobreport.save_digest(home, doc)
    nicks, _src = gitclaim.seat_shop_member_snapshot(home, "redqueen-cursor1")
    assert nicks is not None
    assert "redqueen-cursor1" in nicks
    assert "redqueen-cursor2" in nicks
    assert "redqueen-cloud1" not in nicks
    assert gitclaim.seat_shop_nick_absent(home, "redqueen-cursor1") is False
    assert gitclaim.seat_shop_nick_absent(home, "redqueen-cloud1") is True


def test_offer_to_idle_cursor_without_monitor_bridge(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    doc["machines"]["redqueen"]["online"] = True
    doc["machines"]["redqueen"]["worker_list"] = [
        {
            "nick": "redqueen-cursor2",
            "state": "idle",
            "work": "",
            "updated": "2026-12-12T10:40:00Z",
        },
    ]
    doc["machines"]["redqueen"]["shop_irc_nicks"] = []
    doc["machines"]["redqueen"]["shop_members_ts"] = "2026-12-12T10:40:00Z"
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_mrb_row()], "accepted": [], "done": []},
    )
    said: list[tuple[str, str]] = []
    n = gitclaim.offer_to_idle_seats(
        home,
        say=lambda ch, t: said.append((ch, t)) or True,
        now=20_000.0,
        live={"redqueen-cursor2"},
    )
    assert n == 1
    assert said
    _ch, line = said[0]
    assert "redqueen-cursor2" in line
    assert "MRB SimonBarnett/plan-mcp#322" in line