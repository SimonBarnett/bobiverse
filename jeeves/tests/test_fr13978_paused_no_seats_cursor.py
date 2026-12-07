"""FR #13978: paused no seats / online_zero_workers vs live cursor idle seats."""

from __future__ import annotations

import json
from pathlib import Path

import bobreport
import gitclaim
import registered_machines as rm
import stuck_job_sweep as sweep

from digest_shop_seed import stamp_shop_irc_nicks  # noqa: E402


def _home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return home


def test_machine_digest_worker_count_empty_list_falls_back_to_workers():
    ent = {
        "online": True,
        "worker_list": [],
        "workers": [
            {"nick": "flamingo-cursor1", "state": "idle"},
            {"nick": "flamingo-cursor2", "state": "idle"},
        ],
    }
    assert bobreport.machine_digest_worker_count(ent) == 2
    assert bobreport.machine_digest_worker_count({"online": True}) is None
    assert sweep.classify_empty_online_machines({"flamingo": ent}, 3) == []


def test_live_seat_nicks_cursor_under_workers_stale_export(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "workers_stale": True,
        "worker_list": [
            {"nick": "flamingo-cursor1", "state": "idle"},
            {"nick": "flamingo-17068", "state": "idle"},
        ],
        "shop_irc_nicks": ["flamingo-cursor1", "flamingo-cursor2"],
    }
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    monkeypatch.setattr(
        "chan_workers.remembered_shop_irc_nicks",
        lambda _h, _m: {"flamingo-17068"},
    )
    live = gitclaim.live_seat_nicks(home)
    assert "flamingo-cursor1" in live
    assert "flamingo-17068" not in live


def test_live_seat_nicks_cursor_from_last_good_when_list_empty(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "workers_stale": True,
        "worker_list": [],
        "workers_last_good": [{"nick": "flamingo-cursor2", "state": "idle"}],
        "workers_last_good_at": "2026-12-07T16:00:00Z",
        "shop_irc_nicks": ["flamingo-cursor2"],
    }
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    monkeypatch.setattr(
        "chan_workers.remembered_shop_irc_nicks",
        lambda _h, _m: set(),
    )
    live = gitclaim.live_seat_nicks(home)
    assert "flamingo-cursor2" in live


def test_stuck_sweep_not_paused_when_digest_idle_cursor(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    doc["machines"]["flamingo"]["online"] = True
    doc["machines"]["flamingo"]["worker_list"] = [
        {"nick": "flamingo-cursor1", "state": "idle", "work": ""},
        {"nick": "flamingo-cursor2", "state": "idle", "work": ""},
    ]
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "MRB",
                    "id": "#13742",
                    "seq": 1,
                    "ts": "2026-12-07T16:00:00Z",
                    "line": "MRB",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/1",
                    "labels": [],
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    report = sweep.run_stuck_sweep(
        home,
        now=1_900_000_000.0,
        live=set(),
        idle=set(),
        activity={},
        last_bored={},
        open_items=[],
        act=False,
    )
    assert report.get("paused") != "no seats"


def test_mrb8445_online_zero_workers_skips_workers_paint(tmp_path):
    machines = {
        "flamingo": {
            "online": True,
            "worker_list": [],
            "workers": [{"nick": "flamingo-cursor1"}, {"nick": "flamingo-cursor2"}],
        }
    }
    found = sweep.classify_empty_online_machines(machines, 2)
    assert found == []