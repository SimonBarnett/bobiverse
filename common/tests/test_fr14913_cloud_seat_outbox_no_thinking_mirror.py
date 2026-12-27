"""FR #14913: cloud seat programs must not mirror agent thinking into outbox.txt."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import ear_cloud_workers as ecw  # noqa: E402
from outbox_io import outbox_append_refuse_reason, outbox_send_refuse_reason  # noqa: E402

SEAT_SESSION = ROOT / "bob" / "dotnet" / "BobEar.Host" / "SeatSession.cs"
AGENT_THINK = ROOT / "bob" / "dotnet" / "BobEar.Host" / "AgentThink.cs"

DONE = (
    "PRIVMSG #flamingo :DONE FR SimonBarnett/bobiverse#14913 "
    "https://github.com/SimonBarnett/bobiverse/pull/1"
)


def test_agent_think_class_removed_from_host():
    assert not AGENT_THINK.is_file(), "AgentThink must not mirror stream-json thinking to outbox"


def test_seat_session_does_not_wire_agent_think_to_outbox():
    text = SEAT_SESSION.read_text(encoding="utf-8")
    assert "AgentThink" not in text


def test_outbox_refuse_thinking_bare_and_privmsg():
    bare = "thinking The user wants me to read the prompt first."
    assert outbox_send_refuse_reason(bare) == "agent-thinking"
    assert outbox_append_refuse_reason(bare) == "agent-thinking"
    wrapped = f"PRIVMSG #flamingo :{bare}"
    assert outbox_send_refuse_reason(wrapped) == "agent-thinking"
    assert outbox_send_refuse_reason(DONE) is None


def test_seat_prompt_names_outbox_helper_and_forbids_prose():
    text = SEAT_SESSION.read_text(encoding="utf-8")
    assert "Add-BobiverseOutboxLine.ps1" in text
    assert "Never append thinking" in text


def test_append_seat_outbox_refuses_thinking(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    refused = ecw.append_seat_outbox(box, "#flamingo", "thinking must not land here")
    assert refused == ""
    assert not box.exists() or box.read_text(encoding="utf-8") == ""
    wire = ecw.append_seat_outbox(box, "#flamingo", "ACK FR SimonBarnett/bobiverse#14913")
    assert "ACK FR" in wire
    assert "ACK FR" in box.read_text(encoding="utf-8")


def test_append_seat_outbox_allows_cloud_monitoring(tmp_path: Path):
    """Program cloud monitoring must still append; drain gate is separate (FR #14438)."""
    box = tmp_path / "outbox.txt"
    wire = ecw.append_seat_outbox(box, "#flamingo", "cloud: status RUNNING")
    assert wire == "cloud: status RUNNING"
    assert "cloud: status RUNNING" in box.read_text(encoding="utf-8")