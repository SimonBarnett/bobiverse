"""FR #13654: pool merge (lastSeen) must not drop a fresh worker-work row (e.g. marchhare-cursor1)."""
from __future__ import annotations

from pathlib import Path

import bobreport

MID = "marchhare"
C1 = f"{MID}-cursor1"
C2 = f"{MID}-cursor2"
FR_WORK = "SimonBarnett/bobiverse FR #13618"


def _roster(home: Path) -> None:
    (home / "registered-machines.json").write_text(
        '{"v":1,"machines":["marchhare"]}',
        encoding="utf-8",
    )
    bobreport._SEAT_ROSTER_CACHE["key"] = None


def test_pool_heartbeat_after_worker_work_keeps_both_cursor_seats(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _roster(tmp_path)
    assert bobreport.apply_callback(
        tmp_path,
        {
            "op": "worker-work",
            "machine": MID,
            "nick": C1,
            "state": "doing",
            "work": FR_WORK,
        },
        briefer_nick="Bob-marchhare",
    ).changed
    assert bobreport.apply_callback(
        tmp_path,
        {
            "op": "worker-work",
            "machine": MID,
            "nick": C2,
            "state": "doing",
            "work": "SimonBarnett/bobiverse FR #13621",
        },
        briefer_nick="Bob-marchhare",
    ).changed
    assert bobreport.apply_callback(
        tmp_path,
        {
            "op": "merge",
            "machine": MID,
            "online": True,
            "lastSeen": "2026-12-06T15:20:01.000000Z",
            "weekly": 42,
        },
        briefer_nick="Bob-marchhare",
    ).ok
    ent = (bobreport.load_digest(tmp_path).get("machines") or {}).get(MID) or {}
    rows = bobreport.worker_list_for_export(ent)
    nicks = {r.get("nick") for r in rows}
    assert C1 in nicks and C2 in nicks
    assert any(r.get("nick") == C1 and r.get("state") == "doing" for r in rows)


def test_union_worker_list_floor_reinstates_dropped_row():
    ent = {
        "worker_list": [
            {"nick": C2, "state": "doing", "work": "job2", "updated": "2026-12-06T15:20:00Z"},
        ],
    }
    floor = [
        {"nick": C1, "state": "doing", "work": FR_WORK, "updated": "2026-12-06T15:20:01Z"},
        {"nick": C2, "state": "doing", "work": "job2", "updated": "2026-12-06T15:20:00Z"},
    ]
    bobreport._union_worker_list_floor(ent, floor)
    nicks = {r["nick"] for r in bobreport._coerce_worker_list(ent["worker_list"])}
    assert C1 in nicks and C2 in nicks


def test_parse_shop_seat_nick_cursor():
    assert bobreport.parse_shop_seat_nick("marchhare-cursor1") == ("marchhare", "cursor1")