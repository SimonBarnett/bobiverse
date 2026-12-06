"""FR #13798: stdout_stopped GIVEUP must skip intake when outbox already has DONE (flamingo MRB #13791)."""
from __future__ import annotations

import re
from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"
WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"

# Glued outbox tail from flamingo-cursor1 (MRB #13791 PASS then FR #12270 on one line).
OUTBOX_13798_BLOB = (
    "PRIVMSG #flamingo :DONE MRB SimonBarnett/bobiverse#13791 PASS "
    "https://github.com/SimonBarnett/bobiverse/pull/13791"
    "PRIVMSG #flamingo :DONE FR SimonBarnett/bobiverse#12270 "
    "https://github.com/SimonBarnett/bobiverse/pull/13799"
)

_TERMINAL_PULL = re.compile(
    r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+",
    re.IGNORECASE,
)
_ORPHAN_SGR = re.compile(r"(?<!\x1b)\d{1,3}(?:;\d{1,3})*m")


def _flatten(blob: str) -> str:
    return _ORPHAN_SGR.sub("", blob.replace("\r", " "))


def _terminal_wire_in_blob(blob: str, task: str, repo: str, num: str) -> str | None:
    flat = _flatten(blob)
    embedded = re.search(
        rf"(?is)(?:PRIVMSG\s+\S+\s*:)?\s*"
        rf"((?:DONE|GIVEUP)\s+{re.escape(task)}\s+{re.escape(repo)}#{re.escape(num)}\b[^\r\n`]*)",
        flat,
    )
    if not embedded:
        return None
    line = embedded.group(1).strip()
    if _TERMINAL_PULL.search(line):
        return line
    tail = flat[embedded.start() : embedded.start() + 2048]
    url = _TERMINAL_PULL.search(tail)
    return f"{line} {url.group(0)}" if url else line


def test_terminal_wire_finds_done_mrb_13791_in_glued_outbox_blob():
    wire = _terminal_wire_in_blob(
        OUTBOX_13798_BLOB, "MRB", "SimonBarnett/bobiverse", "13791"
    )
    assert wire is not None
    assert wire.startswith("DONE MRB SimonBarnett/bobiverse#13791")
    assert "https://github.com/SimonBarnett/bobiverse/pull/13791" in wire


def test_report_giveup_scans_outbox_before_stdout_stopped_intake():
    text = SESSION.read_text(encoding="utf-8")
    assert "SkipGiveUpIntakeWhenDoneAlreadyWritten" in text
    block = text.split("static bool SkipGiveUpIntakeWhenDoneAlreadyWritten", 1)[1].split(
        "static string ReadSeatOutboxBlob", 1
    )[0]
    assert "outbox" in block
    assert "ReadSeatOutboxBlob" in block
    assert "GIVEUP-intake-skipped" in block


def test_fr13798_issue_title_is_ear_cloud_giveup_receipt_skip_fr():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = (
        "GIVEUP MRB SimonBarnett/bobiverse#13791 stdout_stopped nick=flamingo-cursor1"
    )
    body = (
        "Seat flamingo-cursor1 gave up MRB SimonBarnett/bobiverse#13791 "
        "because stdout_stopped."
    )
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=("via-intake",))
        == "ear_cloud_giveup_intake_receipt"
    )


def test_seat_wire_terminal_blob_documents_fr13798_class():
    text = WIRE.read_text(encoding="utf-8")
    assert "TerminalWireInBlob" in text
    assert "FlattenAgentLogBlob" in text