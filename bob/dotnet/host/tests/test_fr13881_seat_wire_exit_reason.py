"""FR #13881: GIVEUP reasons must cite TUI-glued session-start tails, not unknown."""
from __future__ import annotations

import re

# Substrings from intake SimonBarnett/bobiverse#13881 (marchhare-cursor2 MRB #13879).
ISSUE_13881_BLOB = (
    "0;grok\x07 Grok Build  2.0.13 Welcome to the new Grok Build "
    "Starting session… 0.2s Queued 1 #1 Read and carry out the job "
    "agent-exit code=unknown"
)

_ORPHAN_SGR = re.compile(r"(?<!\x1b)\d{1,3}(?:;\d{1,3})*m")
_QUEUED = re.compile(r"Queued\s+\d+", re.IGNORECASE)


def _flatten(blob: str) -> str:
    text = (blob or "").replace("\r", " ")
    text = re.sub(r"\x1b\][^\x07]*\x07|\x1b\[[0-9;?]*[A-Za-z]|\x1b.", "", text)
    return _ORPHAN_SGR.sub("", text)


def _session_abort_reason(blob: str) -> str:
    flat = _flatten(blob)
    if not flat.strip():
        return ""
    if "choose a sign-in method" in flat.lower() or "sign in with " in flat.lower():
        return ""
    if "thinking" in flat.lower():
        return "agent exited while still thinking"
    if (
        "starting session" in flat.lower()
        or "welcome to the new grok build" in flat.lower()
        or _QUEUED.search(flat)
    ):
        return "agent exited during session start"
    return ""


def _exit_reason(blob: str, code: str) -> str:
    session = _session_abort_reason(blob)
    if session:
        return session
    if code.lower() == "unknown":
        return "agent exited before exit code was recorded (agent.exit missing)"
    return f"agent exited {code} and the log did not say why"


def test_fr13881_intake_blob_is_session_start_not_unknown():
    assert _session_abort_reason(ISSUE_13881_BLOB) == "agent exited during session start"
    assert _exit_reason(ISSUE_13881_BLOB, "unknown") == "agent exited during session start"


def test_fr13881_unknown_without_tui_gets_missing_exit_file():
    assert _session_abort_reason("ok\nstill working\n") == ""
    assert (
        _exit_reason("ok\nstill working\n", "unknown")
        == "agent exited before exit code was recorded (agent.exit missing)"
    )


def _is_transient(reason: str) -> bool:
    text = (reason or "").strip().lower()
    return text in (
        "agent exited while still thinking",
        "agent exited during session start",
    )


def test_fr14572_session_abort_is_transient_not_giveup_class():
    assert _is_transient(_session_abort_reason("Thinking about it"))
    assert _is_transient(_exit_reason(ISSUE_13881_BLOB, "unknown"))
    assert not _is_transient("http-400")