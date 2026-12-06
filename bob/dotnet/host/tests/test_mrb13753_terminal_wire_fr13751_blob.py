"""MRB #13753: behavioral orphan-SGR + embedded DONE match on intake #13751 blob."""
from __future__ import annotations

import re

# Redacted substring from intake #13751 (TUI-glued PRIVMSG + foreign-repo MRB DONE).
ISSUE_13751_BLOB = (
    "38;2;108;108;108;48;2;20;20;20m• Appended to outbox.txt: "
    "PRIVMSG #redqueen :DONE MRB SimonBarnett/jeeves-mcp#122 "
    "https://github.com/SimonBarnett/jeeves-mcp/pull/122 "
    "agent-stop reason=stdout_stopped"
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


def test_mrb13753_orphan_sgr_strips_tui_prefix_before_done_match():
    flat = _flatten(ISSUE_13751_BLOB)
    assert "38;2;108" not in flat
    assert "DONE MRB SimonBarnett/jeeves-mcp#122" in flat


def test_mrb13753_embedded_done_includes_pull_url_on_intake_blob():
    wire = _terminal_wire_in_blob(ISSUE_13751_BLOB, "MRB", "SimonBarnett/jeeves-mcp", "122")
    assert wire is not None
    assert wire.startswith("DONE MRB SimonBarnett/jeeves-mcp#122")
    assert "https://github.com/SimonBarnett/jeeves-mcp/pull/122" in wire