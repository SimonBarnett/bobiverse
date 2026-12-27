"""FR #14794: refuse PRIVMSG-wrapped and glued agent thinking in seat outbox."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bob_worker as bw  # noqa: E402
from outbox_io import outbox_append_refuse_reason, outbox_send_refuse_reason  # noqa: E402

DONE = (
    "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14794 "
    "https://github.com/SimonBarnett/bobiverse/pull/1"
)
THINKING_PRIVMSG = "PRIVMSG #redqueen :thinking The user wants me to read the failure output first."
GLUED = (
    "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14794 "
    "https://github.com/SimonBarnett/bobiverse/pull/1thinking The user wants more."
)


@pytest.mark.parametrize(
    "line,reason",
    [
        ("thinking Starting the failure triage.", "agent-thinking"),
        (THINKING_PRIVMSG, "agent-thinking"),
        (GLUED, "agent-thinking"),
        ("PRIVMSG #redqueen :status RUNNING", "non-wire privmsg"),
        (DONE, None),
        ("ACK FR SimonBarnett/bobiverse#14794", None),
    ],
)
def test_send_refuse_agent_thinking(line: str, reason: str | None):
    assert outbox_send_refuse_reason(line) == reason


def test_append_refuses_thinking_privmsg(tmp_path: Path):
    path = tmp_path / "outbox.txt"
    bw.ensure_outbox(path)
    assert outbox_append_refuse_reason(THINKING_PRIVMSG) == "agent-thinking"
    assert bw.append_outbox_line(path, THINKING_PRIVMSG) is False
    assert bw.append_outbox_line(path, DONE) is True
    assert "DONE FR" in path.read_text(encoding="utf-8")


def test_drain_skips_thinking_privmsg(tmp_path: Path):
    out = tmp_path / "outbox.txt"
    out.write_text("\n".join([DONE, THINKING_PRIVMSG, "thinking bare prose"]) + "\n", encoding="utf-8")
    logs: list[str] = []
    sent: list[str] = []

    class FakeIrc:
        shop = "#redqueen"

        def say(self, target, text):
            sent.append(text)
            return True

    n = bw.drain_outbox(out, FakeIrc(), logs.append)
    assert n == 1
    assert "DONE FR" in sent[0]
    assert any("refused agent-thinking" in m for m in logs)


def test_agent_think_never_appends_to_outbox():
    """FR #14913: remove AgentThink outbox mirroring; legacy file must not append."""
    seat = (ROOT / "bob" / "dotnet" / "BobEar.Host" / "SeatSession.cs").read_text(encoding="utf-8")
    assert "AgentThink" not in seat
    path = ROOT / "bob" / "dotnet" / "BobEar.Host" / "AgentThink.cs"
    if path.is_file():
        src = path.read_text(encoding="utf-8")
        assert "AppendAllText" not in src
        assert "File.AppendAllText" not in src


def test_cloud_worker_shop_talk_skips_thinking():
    src = (ROOT / "bob" / "dotnet" / "SeatWorker" / "CloudCursorWorker.cs").read_text(encoding="utf-8")
    assert "FR #14794" in src
    assert 'StartsWith("thinking "' in src