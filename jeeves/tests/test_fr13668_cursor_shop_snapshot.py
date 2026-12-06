"""FR #13668: cursor seats belong in shop member snapshot and workers_stale live set."""

from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines as rm

from digest_shop_seed import stamp_shop_irc_nicks


def _fleet_home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return home


def test_fr13668_seat_shop_member_snapshot_resolves_cursor_machine(tmp_path, monkeypatch):
    home = _fleet_home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "shop_irc_nicks": ["flamingo-cursor1", "bob-flamingo"],
        "shop_members_ts": "2026-12-06T18:00:00Z",
    }
    bobreport.save_digest(home, doc)
    nicks, when = gitclaim.seat_shop_member_snapshot(home, "flamingo-cursor1")
    assert nicks is not None
    assert "flamingo-cursor1" in nicks
    assert when


def test_fr13668_live_seat_nicks_keeps_cursor_under_workers_stale(tmp_path, monkeypatch):
    home = _fleet_home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "workers_stale": True,
        "worker_list": [
            {
                "nick": "flamingo-cursor1",
                "state": "idle",
                "work": "",
                "updated": "2026-12-06T18:00:00Z",
            }
        ],
    }
    stamp_shop_irc_nicks(doc["machines"]["flamingo"])
    bobreport.save_digest(home, doc)
    live = gitclaim.live_seat_nicks(home)
    assert "flamingo-cursor1" in live