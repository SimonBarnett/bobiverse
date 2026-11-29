# -*- coding: utf-8 -*-
"""FR #10481: Cursor seats GIVEUP on waiting-for-interaction (not HangDetector)."""
from __future__ import annotations

import json
from pathlib import Path

import bob_worker as bw


def _ask_tool_line(ts: str | None = None):
    row = {
        "role": "assistant",
        "message": {
            "content": [{"type": "tool_use", "name": "AskQuestion", "input": {"questions": []}}],
        },
    }
    if ts:
        row["ts"] = ts
    return json.dumps(row)


def _user_line(text: str = "pick one"):
    return json.dumps(
        {
            "role": "user",
            "message": {"content": [{"type": "text", "text": text}]},
        }
    )


def test_probe_cursor_interaction_pending_none_when_missing(tmp_path: Path):
    assert bw.probe_cursor_interaction_pending_age(tmp_path / "nope.jsonl") is None


def test_probe_cursor_interaction_pending_ask_question(tmp_path: Path):
    p = tmp_path / "chat.jsonl"
    t0 = "2026-11-29T13:45:49.000Z"
    p.write_text(_ask_tool_line(t0) + "\n", encoding="utf-8")
    start = bw._parse_iso_ts(t0)
    assert start is not None
    age = bw.probe_cursor_interaction_pending_age(p, now_wall=start + 90.0)
    assert age is not None
    assert 89.0 <= age <= 91.0


def test_probe_cursor_interaction_cleared_by_user_reply(tmp_path: Path):
    p = tmp_path / "chat.jsonl"
    t0 = "2026-11-29T13:45:49.000Z"
    p.write_text(_ask_tool_line(t0) + "\n" + _user_line() + "\n", encoding="utf-8")
    start = bw._parse_iso_ts(t0)
    assert bw.probe_cursor_interaction_pending_age(p, now_wall=start + 90.0) is None


def test_cursor_interaction_watch_giveup_after_threshold():
    w = bw.CursorInteractionPendingWatch(pending_s=60.0)
    assert w.tick(None, 0.0) is None
    assert w.tick(30.0, 1.0) is None
    assert w.tick(60.0, 2.0) == "giveup"


def test_rules_text_agent_forbids_ask_question(tmp_path: Path):
    text = bw.rules_text(str(tmp_path), "agent")
    assert "AskQuestion" in text
    assert "never wait on a person" in text.lower()


def test_check_cursor_waiting_for_interaction_giveup(tmp_path: Path, monkeypatch):
    transcript = tmp_path / "t.jsonl"
    t0 = "2026-11-29T13:45:49.000Z"
    start_wall = bw._parse_iso_ts(t0)
    assert start_wall is not None
    transcript.write_text(_ask_tool_line(t0) + "\n", encoding="utf-8")
    monkeypatch.setattr(bw.time, "time", lambda: start_wall + 120.0)

    class FakeProc:
        pid = 1

        def poll(self):
            return None

    class FakeRelay:
        last_unacked = None
        on_inject = None
        hold_assigns_while = None
        on_hold_assign = None

        def set_target(self, _t):
            pass

        def hold(self, _m):
            pass

        def release_held_assigns(self):
            return 0

    class FakeBored:
        _ack_open = True
        _ack_job_key = "FR SimonBarnett/bobiverse#10481"

    logs: list[str] = []
    giveups: list[tuple[str, str]] = []
    restarts: list[str] = []

    sup = bw.Supervisor(
        kind="cursor",
        exe=r"C:\fake\cursor.cmd",
        cwd=str(tmp_path / "worker"),
        machine="redqueen",
        nick="redqueen-1",
        run_dir=tmp_path / "run",
        irc=None,
        relay=FakeRelay(),
        log=logs.append,
        spawn=lambda spec, env: FakeProc(),
        kill=lambda pid: True,
        probe=lambda pid: bw.Sample(True, True, 1),
        detector=bw.HangDetector(not_responding_s=9999, silent_s=9999),
        health_interval_s=5.0,
        startup_grace_s=0.0,
        clock=lambda: 0.0,
        backoff=(0.0,),
        restart_max=3,
    )
    sup.proc = FakeProc()
    sup.bored = FakeBored()
    sup.cursor_interaction_watch = bw.CursorInteractionPendingWatch(pending_s=60.0)
    monkeypatch.setattr(sup, "_cursor_interaction_transcript_path", lambda: transcript)
    monkeypatch.setattr(
        sup, "_release_seat_giveup_job", lambda k, r: giveups.append((k, r))
    )
    monkeypatch.setattr(sup, "restart_agent", lambda reason: restarts.append(reason))

    assert sup._check_cursor_waiting_for_interaction(sup.proc) is True
    assert giveups == [
        ("FR SimonBarnett/bobiverse#10481", "waiting-for-interaction")
    ]
    assert restarts == ["waiting-for-interaction"]
    assert any("waiting-for-interaction" in m for m in logs)