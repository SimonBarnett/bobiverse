"""FR #12512: unsigned or empty agent.exe does not connect or HELO."""
from __future__ import annotations

import ear_cloud_workers as ecw


def test_unsigned_agent_exe_blocks_before_connect():
    logs = []
    result = ecw.run_one_seat(
        host="irc.example",
        port=6697,
        nick="flamingo-cursor1",
        shop="#flamingo",
        model="composer-2.5",
        build="test",
        api_key="",
        key_env={"BOB_CLOUD_EXE": "agent.exe", "BOB_AGENT_EXE_SIGNED": "0"},
        install_root=".",
        log=logs.append,
    )
    assert result == "no_tokens_remaining"
    assert not any("HELO" in line for line in logs)


def test_healthy_agent_exe_is_not_blocked(monkeypatch):
    monkeypatch.setattr(ecw, "cursor_tokens_message", lambda *a, **k: "")
    reason = ecw.cloud_seat_block_reason(
        ".",
        {"BOB_CLOUD_EXE": "agent.exe", "BOB_AGENT_EXE_SIGNED": "1"},
    )
    assert reason == ""
