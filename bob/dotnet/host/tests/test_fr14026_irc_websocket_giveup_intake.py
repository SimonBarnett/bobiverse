"""FR #14026: IRC WebSocket closed must not file GIVEUP intake when agent.log already has DONE."""
from __future__ import annotations

from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"

ISSUE_14026_BLOB = (
    "Appended to outbox.txt: "
    "PRIVMSG #flamingo :DONE MRB SimonBarnett/bobiverse#14023 "
    "https://github.com/SimonBarnett/bobiverse/pull/14023 "
)


def test_report_giveup_skips_intake_for_any_reason_when_done_in_log_or_outbox():
    text = SESSION.read_text(encoding="utf-8")
    block = text.split("static void ReportGiveUp", 1)[1].split("static string Tail", 1)[0]
    assert "SkipGiveUpIntakeWhenDoneAlreadyWritten" in block
    assert "stdout_stopped" not in block


def test_drop_transport_recovers_done_from_agent_log_before_handback():
    text = SESSION.read_text(encoding="utf-8")
    drop = text.split("async Task DropTransport", 1)[1].split("void StopAgentOnTransport", 1)[0]
    assert "TerminalWireInBlob(CurrentRun(logPath), _job)" in drop
    assert "transport-log-done" in drop


def test_fr14026_issue_title_is_ear_cloud_giveup_receipt_skip_fr():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = (
        "GIVEUP MRB SimonBarnett/bobiverse#14023 The IRC WebSocket closed. nick=flamingo-cursor1"
    )
    body = (
        "Seat flamingo-cursor1 gave up MRB SimonBarnett/bobiverse#14023 because "
        "The IRC WebSocket closed..\n\nstdout:\n" + ISSUE_14026_BLOB
    )
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=("via-intake",))
        == "ear_cloud_giveup_intake_receipt"
    )