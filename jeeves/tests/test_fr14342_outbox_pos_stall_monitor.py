"""FR #14342: monitor outbox_pos_stall + shop-wire feed confirmation."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import shop_wire_assign as sw  # noqa: E402


def _fixture_idle_offerable():
    return {
        "ok": False,
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"},
        ],
        "offerable_for_live_seats": 1,
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#1",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/1",
            },
        ],
    }


def test_fr14342_shop_wire_feed_not_confirmed_when_pos_stuck(tmp_path: Path) -> None:
    outbox = tmp_path / "outbox.txt"
    chair = tmp_path / ".jeeves"
    chair.mkdir()
    trace = chair / "cmd-trace.log"
    trace.write_text("old\n", encoding="utf-8")
    past = time.time() - 3600.0
    import os

    os.utime(trace, (past, past))

    payload = sw.intervene_shop_wire_from_report(
        _fixture_idle_offerable(),
        outbox=outbox,
        chair_home=chair,
    )
    assert payload["written_count"] == 2
    assert payload["feed_confirmed"] is False
    assert payload["findings"]


def test_outbox_pos_stall_check_stalled(tmp_path: Path, monkeypatch) -> None:
    import outbox_pos_stall as ops  # noqa: E402

    chair = tmp_path / ".jeeves"
    chair.mkdir()
    out = chair / "outbox.txt"
    out.write_text("queued\n", encoding="utf-8")
    from _common import ensure_script_dir_on_path

    ensure_script_dir_on_path("irc_agent.py")
    import irc_agent

    irc_agent.save_outbox_pos(out, 0)
    pos = irc_agent.outbox_pos_path(out)
    past = time.time() - 300.0
    import os

    os.utime(pos, (past, past))
    os.utime(out, (time.time(), time.time()))
    monkeypatch.setenv("BOB_OUTBOX_STALL_S", "60")

    monkeypatch.setattr(ops, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(ops, "_port_listening", lambda *_a, **_k: True)

    args = SimpleNamespace(chair_home=str(chair), digest_home="", no_heal=True)
    payload, code = ops.check(args)
    assert code == 1
    assert payload["stalled"] is True
    assert payload["findings"]