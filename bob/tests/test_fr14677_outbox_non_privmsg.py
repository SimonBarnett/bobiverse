"""FR #14677: refuse non-PRIVMSG thinking lines in seat outbox append and drain."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw

import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
from outbox_io import outbox_append_refuse_reason  # noqa: E402

DONE = (
    "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14677 "
    "https://github.com/SimonBarnett/bobiverse/pull/1"
)
THINKING_LINES = [
    "I need to read the failure output first.",
    "Checking whether the harness already covers this case.",
    "<thinking>This must not ship to IRC</thinking>",
]


def test_append_refuses_each_thinking_line(tmp_path: Path):
    path = tmp_path / "outbox.txt"
    bw.ensure_outbox(path)
    for line in THINKING_LINES:
        expected = "agent-thinking" if line.lower().startswith("thinking ") else "non-wire bare line"
        assert outbox_append_refuse_reason(line) == expected
        assert bw.append_outbox_line(path, line) is False
    assert path.read_text(encoding="utf-8") == ""


def test_drain_skips_thinking_keeps_done(tmp_path: Path):
    out = tmp_path / "outbox.txt"
    out.write_text("\n".join([DONE] + THINKING_LINES) + "\n", encoding="utf-8")
    logs: list[str] = []
    sent: list[str] = []

    class FakeIrc:
        shop = "#redqueen"

        def say(self, target, text):
            sent.append(text)
            return True

    n = bw.drain_outbox(out, FakeIrc(), logs.append)
    assert n == 1
    assert len(sent) == 1
    assert "DONE FR" in sent[0]
    refused = [m for m in logs if "refused non-wire bare line" in m or "refused agent-thinking" in m]
    assert len(refused) == len(THINKING_LINES)


def test_program_bare_ack_still_appends(tmp_path: Path):
    path = tmp_path / "outbox.txt"
    bw.ensure_outbox(path)
    assert bw.append_outbox_line(path, "ACK FR SimonBarnett/bobiverse#14677") is True
    assert "ACK FR" in path.read_text(encoding="utf-8")