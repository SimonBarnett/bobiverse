"""FR #13771: marchhare stdout_stopped after jeeves-mcp#134 MRB DONE (audit receipt + wire recovery)."""
from __future__ import annotations

import re
from pathlib import Path

WIRE = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatWire.cs"

# Redacted TUI-glued tail from intake #13771 (marchhare-cursor2, MRB jeeves-mcp#134).
ISSUE_13771_BLOB = (
    "Outbox: DONE MRB SimonBarnett/jeeves-mcp#134 PASS "
    "https://github.com/SimonBarnett/jeeves-mcp/pull/134 "
    "appended (no ACK). Harvest queued to bobiverse PR #13766. "
    "38;2;108;108;108m agent-stop reason=stdout_stopped"
)

_ORPHAN_SGR = re.compile(r"(?<!\x1b)\d{1,3}(?:;\d{1,3})*m")
_TERMINAL_PULL = re.compile(
    r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+",
    re.IGNORECASE,
)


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


def test_terminal_wire_finds_done_mrb_jeeves_134_in_fr13771_blob():
    wire = _terminal_wire_in_blob(
        ISSUE_13771_BLOB, "MRB", "SimonBarnett/jeeves-mcp", "134"
    )
    assert wire is not None
    assert wire.startswith("DONE MRB SimonBarnett/jeeves-mcp#134")
    assert "https://github.com/SimonBarnett/jeeves-mcp/pull/134" in wire


def test_fr13771_issue_title_is_ear_cloud_giveup_receipt_skip_fr():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = (
        "GIVEUP MRB SimonBarnett/jeeves-mcp#134 stdout_stopped nick=marchhare-cursor2"
    )
    body = (
        "Seat marchhare-cursor2 gave up MRB SimonBarnett/jeeves-mcp#134 "
        "because stdout_stopped."
    )
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=("via-intake",))
        == "ear_cloud_giveup_intake_receipt"
    )


def test_seat_wire_terminal_blob_documents_fr13771_class():
    text = WIRE.read_text(encoding="utf-8")
    assert "TerminalWireInBlob" in text
    assert "FlattenAgentLogBlob" in text


def test_fr13771_marchhare_title_skips_fr_without_via_intake_label_fr13834():
    import sys

    root = Path(__file__).resolve().parents[4]
    common = root / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import gitclaim

    title = (
        "GIVEUP MRB SimonBarnett/jeeves-mcp#134 stdout_stopped nick=marchhare-cursor2"
    )
    assert (
        gitclaim.issue_skip_fr_reason(title=title, body="", labels=())
        == "ear_cloud_giveup_intake_receipt"
    )