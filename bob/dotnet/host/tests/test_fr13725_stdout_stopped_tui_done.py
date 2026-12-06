"""FR #13725: recover DONE from TUI-glued agent.log before stdout_stopped GIVEUP."""
from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"
WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"


def test_terminal_wire_scans_flat_blob_for_privmsg_done():
    wire = WIRE.read_text(encoding="utf-8")
    fn = wire.split("public static string? TerminalWireInBlob", 1)[1].split("}\n}", 1)[0]
    assert "FlattenAgentLogBlob(blob)" in fn
    assert "Regex.Match" in fn
    assert "PRIVMSG" in fn


def test_report_giveup_skips_intake_when_stdout_had_done():
    text = SESSION.read_text(encoding="utf-8")
    assert "SkipGiveUpIntakeWhenDoneAlreadyWritten" in text
    block = text.split("static bool SkipGiveUpIntakeWhenDoneAlreadyWritten", 1)[1].split(
        "static string ReadSeatOutboxBlob", 1
    )[0]
    assert "GIVEUP-intake-skipped" in block
    assert "TerminalWireInBlob(source.Item2, job)" in block


def test_fr13725_issue_title_is_ear_cloud_giveup_receipt_skip_fr():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = (
        "GIVEUP MRB SimonBarnett/bobiverse#13718 stdout_stopped nick=redqueen-cursor2"
    )
    body = "Seat redqueen-cursor2 gave up MRB SimonBarnett/bobiverse#13718 because stdout_stopped."
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=("via-intake",))
        == "ear_cloud_giveup_intake_receipt"
    )