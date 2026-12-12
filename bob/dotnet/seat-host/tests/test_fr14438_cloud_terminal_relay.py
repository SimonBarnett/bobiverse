"""FR #14438: seat relay accepts cloud NACK with exact job match."""
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host"
WIRE = (HOST / "SeatWire.cs").read_text(encoding="utf-8")
SESSION = (HOST / "SeatSession.cs").read_text(encoding="utf-8")


def test_fr14438_job_terminal_does_not_substring_match_issue_numbers():
    assert "MatchesJobTerminal" in WIRE
    assert "#(?<num>\\d+)\\b" in WIRE
    assert "payload.Contains(marker" not in SESSION