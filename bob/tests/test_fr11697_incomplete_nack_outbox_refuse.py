"""FR #11697: refuse bare NACK/GIVEUP job wire (no reason) before IRC send."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw


class _Irc:
    shop = "#redqueen"

    def __init__(self):
        self.sent: list[str] = []

    def say(self, target: str, text: str) -> bool:
        self.sent.append(text)
        return True


def test_incomplete_nack_refuse_reason_unit():
    assert bw.incomplete_nack_refuse_reason("NACK FR SimonBarnett/bobiverse#9143") == (
        "incomplete NACK (FR #11697)"
    )
    assert bw.incomplete_nack_refuse_reason("GIVEUP FR SimonBarnett/bobiverse#9") == (
        "incomplete NACK (FR #11697)"
    )
    assert bw.incomplete_nack_refuse_reason(
        "NACK FR SimonBarnett/bobiverse#1 worktree-create-failed:disk"
    ) is None
    assert bw.incomplete_nack_refuse_reason("NACK FR SimonBarnett/bobiverse#1 busy") is None
    assert bw.incomplete_nack_refuse_reason("DONE FR SimonBarnett/bobiverse#1 https://x/p/1") is None
    assert bw.incomplete_nack_refuse_reason("ACK FR SimonBarnett/bobiverse#1 title") is None


def test_drain_outbox_drops_incomplete_nack(tmp_path: Path):
    ob = tmp_path / "outbox.txt"
    ob.write_text(
        "NACK FR SimonBarnett/bobiverse#9143\n"
        "NACK FR SimonBarnett/bobiverse#9143 already-covered\n",
        encoding="utf-8",
    )
    irc = _Irc()
    logs: list[str] = []
    n = bw.drain_outbox(ob, irc, logs.append)
    assert n == 1
    assert irc.sent == ["NACK FR SimonBarnett/bobiverse#9143 already-covered"]
    assert any("incomplete NACK (FR #11697)" in x for x in logs)