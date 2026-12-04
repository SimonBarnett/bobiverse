"""FR #13122: an agent-host h2 stream death is one restart, not a WER crash."""
from __future__ import annotations

WER_MARKERS = ("application error", "event id 1000", "eventid=1000")
RESTART_MARKERS = ("h2 protocol", "agent-host shell output stream failed")


def grok_pager_restart_record(log_text: str) -> dict | None:
    """One restart record when the log is an h2/agent-host stream failure and not a WER crash."""
    text = (log_text or "").lower()
    if any(marker in text for marker in WER_MARKERS):
        return None
    if not all(marker in text for marker in RESTART_MARKERS):
        return None
    return {"action": "restart", "reason": "agent-host-h2", "count": 1}
