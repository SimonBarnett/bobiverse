"""MRB #13660: DropTransport must hand back whenever _job is set, not only when working is true."""

from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"


def test_mrb13660_drop_transport_checks_job_not_only_working():
    session = SESSION.read_text(encoding="utf-8")
    drop = session.split("async Task DropTransport", 1)[1].split("void StopAgentOnTransport", 1)[0]
    assert "if (_job != null)" in drop
    assert "if (working && _job != null)" not in drop