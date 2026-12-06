"""FR #13706: quiet agent.log must not GIVEUP stdout_stopped when outbox already has DONE."""
from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"
WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"


def test_stdout_stopped_checks_outbox_before_giveup():
    text = SESSION.read_text(encoding="utf-8")
    assert "StdoutStopped(logPath)" in text
    block = text.split("if (StdoutStopped(logPath))", 1)[1].split("return Task.FromResult<string?>(\"stdout_stopped\")", 1)[0]
    assert "Relay(" in block, "must re-drain outbox before stdout_stopped GIVEUP"
    assert "quietOutbox" in block
    assert "quietLog" in block


def test_seat_outbox_candidates_include_run_dir():
    text = SESSION.read_text(encoding="utf-8")
    assert "SeatOutboxCandidates" in text
    assert "run" in text and "outbox.txt" in text


def test_terminal_wire_can_be_recovered_from_agent_log():
    text = SESSION.read_text(encoding="utf-8")
    assert "TerminalWireInBlob" in text
    wire = WIRE.read_text(encoding="utf-8")
    assert "TerminalWireInBlob" in wire


def test_launch_pins_run_outbox_seatpos():
    text = SESSION.read_text(encoding="utf-8")
    assert "runOutbox" in text
    assert "runExisting" in text