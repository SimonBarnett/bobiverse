"""MRB #13707: stdout_stopped must drain outbox and agent.log before GIVEUP."""
from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"
WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"


def test_stdout_stopped_drains_outbox_then_log_before_giveup():
    text = SESSION.read_text(encoding="utf-8")
    block = text.split("if (StdoutStopped(logPath))", 1)[1].split(
        'return Task.FromResult<string?>(null)', 1
    )[0]
    assert block.index("quietOutbox") < block.index("quietLog") < block.index("stdout_stopped")


def test_terminal_wire_uses_privmsg_body_parser():
    wire = WIRE.read_text(encoding="utf-8")
    fn = wire.split("public static string? TerminalWireInBlob", 1)[1].split("}\n}", 1)[0]
    assert "PrivmsgBody(line)" in fn
    assert "Regex.Match" in fn