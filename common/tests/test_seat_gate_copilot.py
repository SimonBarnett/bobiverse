"""FR #12513: a Copilot seat with no allowance does not connect or HELO."""
from __future__ import annotations

import ear_copilot_seat as seat
import ear_copilot_workers as ecw


def test_copilot_without_allowance_does_not_connect(monkeypatch):
    called = []
    monkeypatch.setattr(ecw, "copilot_block_reason", lambda *a, **k: "no_allowance")
    monkeypatch.setattr(
        seat.socket,
        "create_connection",
        lambda *a, **k: called.append(1),
    )
    seat.run_one_copilot_seat(
        host="irc.example",
        port=6697,
        nick="flamingo-copilot1",
        shop="#flamingo",
        model="copilot",
        build="test",
        install_root=".",
        log=lambda _line: None,
    )
    assert called == []
    assert "copilot" in "flamingo-copilot1"
