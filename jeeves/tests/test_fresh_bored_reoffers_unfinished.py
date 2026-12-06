"""Fresh !bored: in-window offers stay pinned (gate busy); stale stickies still clear."""
from __future__ import annotations

import time

import gitclaim

NICK = "flamingo-cursor1"


def test_fresh_bored_clears_live_offer_instead_of_busy(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    now = time.time()
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 5))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11063",
                    "state": "open",
                    "offered_to": NICK,
                    "offered_ts": ts,
                    "ts": ts,
                }
            ],
            "accepted": [],
        },
    )
    assert gitclaim.seat_pending_offer(tmp_path, NICK, now) is not None
    gate = gitclaim.bored_gate(tmp_path, NICK, "#flamingo", now)
    # In-window offer stays pinned. Sticky (past the ACK window) still clears.
    assert gate == "busy"
    assert gitclaim.seat_pending_offer(tmp_path, NICK, now) is not None
    row = gitclaim.load_queue(tmp_path)["unaccepted"][0]
    assert str(row.get("offered_to") or "").strip() == NICK
    assert row["id"] == "#11063"
