"""FR #13751: stdout_stopped GIVEUP intake when agent.log already carried DONE (jeeves-mcp MRB)."""
from __future__ import annotations

from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"
WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"

# Redacted substring from intake #13751 (TUI-glued PRIVMSG + foreign-repo MRB DONE).
ISSUE_13751_BLOB = (
    "38;2;108;108;108;48;2;20;20;20m• Appended to outbox.txt: "
    "PRIVMSG #redqueen :DONE MRB SimonBarnett/jeeves-mcp#122 "
    "https://github.com/SimonBarnett/jeeves-mcp/pull/122 "
    "agent-stop reason=stdout_stopped"
)


def test_report_giveup_uses_current_run_not_4k_tail():
    block = SESSION.read_text(encoding="utf-8").split("static void ReportGiveUp", 1)[1].split(
        "static string Tail", 1
    )[0]
    assert "CurrentRun(agentLog)" in block
    assert "4000" not in block


def test_flatten_agent_log_strips_orphan_sgr_for_terminal_wire():
    wire = WIRE.read_text(encoding="utf-8")
    assert "OrphanSgr" in wire
    assert "FlattenAgentLogBlob" in wire
    assert "EnrichTerminalWire" in wire
    fn = wire.split("public static string FlattenAgentLogBlob", 1)[1].split("public static string? TerminalWireInBlob", 1)[0]
    assert "OrphanSgr.Replace" in fn


def test_terminal_wire_finds_jeeves_mrb_done_in_fr13751_blob():
    wire = WIRE.read_text(encoding="utf-8")
    assert "TerminalPullUrl" in wire
    assert ISSUE_13751_BLOB.count("DONE MRB") == 1
    assert "SimonBarnett/jeeves-mcp#122" in ISSUE_13751_BLOB
    terminal = wire.split("public static string? TerminalWireInBlob", 1)[1]
    assert "FlattenAgentLogBlob(blob)" in terminal


def test_fr13751_issue_title_is_ear_cloud_giveup_receipt_skip_fr():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = "GIVEUP MRB SimonBarnett/jeeves-mcp#122 stdout_stopped nick=redqueen-cursor2"
    body = "Seat redqueen-cursor2 gave up MRB SimonBarnett/jeeves-mcp#122 because stdout_stopped."
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=("via-intake",))
        == "ear_cloud_giveup_intake_receipt"
    )