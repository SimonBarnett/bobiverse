"""FR #13122 / #12209: agent-host h2 stream death is restartable churn, not a WER crash."""
from __future__ import annotations

import json
from datetime import datetime, timezone

WER_MARKERS = ("application error", "event id 1000", "eventid=1000")
RESTART_MARKERS = ("h2 protocol", "agent-host shell output stream failed")
H2_CHURN_MARKERS = (
    "h2 protocol",
    "agent-host shell output stream failed",
    "daemon watch stopped",
    "the daemon's event stream failed",
)
DAEMON_STARTED = "agent-host daemon started"


def grok_pager_restart_record(log_text: str) -> dict | None:
    """One restart record when the log is an h2/agent-host stream failure and not a WER crash."""
    text = (log_text or "").lower()
    if any(marker in text for marker in WER_MARKERS):
        return None
    if not all(marker in text for marker in RESTART_MARKERS):
        return None
    return {"action": "restart", "reason": "agent-host-h2", "count": 1}


def _parse_unified_ts(line: str) -> datetime | None:
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    raw = str(obj.get("ts") or obj.get("time") or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(raw).astimezone(timezone.utc)
    except ValueError:
        return None


def detect_grok_pager_h2_churn(
    lines: list[str],
    *,
    window_s: int = 600,
    min_daemon_starts: int = 3,
    now: datetime | None = None,
) -> dict | None:
    """True when unified.jsonl shows h2/stream failures plus rapid agent-host daemon restarts."""
    now = now or datetime.now(timezone.utc)
    cutoff = now.timestamp() - max(60, int(window_s))
    daemon_starts = 0
    h2_hits = 0
    for line in lines:
        if not line or not line.strip():
            continue
        lower = line.lower()
        ts = _parse_unified_ts(line)
        if ts is not None and ts.timestamp() < cutoff:
            continue
        if DAEMON_STARTED in lower:
            daemon_starts += 1
        if any(marker in lower for marker in H2_CHURN_MARKERS):
            h2_hits += 1
    if h2_hits < 1 or daemon_starts < min_daemon_starts:
        return None
    return {
        "daemon_starts": daemon_starts,
        "h2_hits": h2_hits,
        "window_s": window_s,
        "reason": "agent-host-h2-churn",
    }


def fingerprint_for(machine: str) -> str:
    mid = str(machine or "").strip().lower() or "unknown"
    return f"grok-pager:agent-host-h2-churn:{mid}"
