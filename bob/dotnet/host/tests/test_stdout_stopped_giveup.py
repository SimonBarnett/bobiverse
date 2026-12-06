"""A live Cursor seat that stops writing stdout must GIVEUP, not sit on the job."""
from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"


def test_quiet_stdout_giveup_reason():
    text = SESSION.read_text(encoding="utf-8")
    assert "stdout_stopped" in text
    assert "TimeSpan.FromMinutes(3)" in text
    assert "StdoutStopped" in text
    assert "GIVEUP-intake" in text
    assert "https://bob.ntsa.uk/bob/v1/intake" in text
    assert '"stdout:\\n"' in text or "stdout:\\n" in text
