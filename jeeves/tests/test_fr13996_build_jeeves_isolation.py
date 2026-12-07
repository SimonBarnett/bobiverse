"""FR #13996: build-jeeves order-dependent failures — isolation regressions."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import bobreport
import gitclaim
import jeeves_locks
import stuck_job_sweep as sweep

REPO = "SimonBarnett/bobiverse"
SEAT = "marchhare-13996"
SHOP = "#marchhare"


def test_fr13996_offer_lock_busy_with_fleet_registry_seeded(tmp_path, monkeypatch):
    """FR #13430 registry autoseed must not turn lock-contention into empty-not-a-seat."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    jeeves_locks.disable_inproc_locks()
    jeeves_locks.enable_inproc_locks()
    home = tmp_path / "h"
    home.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": "#13996",
                    "seq": 13996,
                    "ts": "2026-12-07T17:00:00Z",
                    "line": f"FR {REPO}#13996",
                    "url": f"https://github.com/{REPO}/issues/13996",
                    "title": "work",
                    "state": "open",
                    "event": "issues",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    held = threading.Event()
    release = threading.Event()
    outcome: list[tuple[str, object]] = []

    def holder():
        with gitclaim._lock(home):
            held.set()
            release.wait(5.0)

    t = threading.Thread(target=holder, daemon=True)
    t.start()
    assert held.wait(2.0)
    with gitclaim.bored_reader_try_lock():
        outcome.append(gitclaim.offer_focus_top(home, SEAT, SHOP))
    release.set()
    t.join(timeout=3.0)
    assert outcome[0][0] == "lock_busy"


def test_fr13996_stuck_pause_ignores_doing_digest_worker(tmp_path, monkeypatch):
    """FR #13978 capacity must not treat verdicted doing rows as available seats."""
    home = tmp_path / "digest"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    home.mkdir()
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    (home / "registered-machines.json").write_text(
        '{"v":1,"machines":["flamingo"]}',
        encoding="utf-8",
    )
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "worker_list": [
            {"nick": "flamingo-15400", "state": "doing", "work": "bobiverse MRB #1"},
        ],
    }
    bobreport.save_digest(home, doc)
    gitclaim.queue_path(home).write_text(
        '{"unaccepted":[],"accepted":[],"done":[{"repo":"'
        + REPO
        + '","task":"MRB","id":"#1","result":"PASS","done_by":"flamingo-15400"}]}',
        encoding="utf-8",
    )
    report = sweep.run_stuck_sweep(
        home,
        now=1_700_000_000.0,
        live=set(),
        idle=set(),
        activity={},
        open_items=[],
        act=True,
        fuel_ok=True,
    )
    assert report.get("paused") == "no seats"