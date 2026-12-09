"""FR #14171: durable stamps for the external Airc silent watchdog.

Never raises. No secrets in stamp files.
"""
from __future__ import annotations

import time
from pathlib import Path

SHELL_INFLIGHT_NAME = "shell-inflight.stamp"
CMD_HEARTBEAT_NAME = "cmd-heartbeat.stamp"
COOLDOWN_NAME = "watchdog-cooldown.until"
LOG_NAME = "airc-watchdog.log"


def _home_path(home, name: str) -> Path:
    return Path(home) / name


def read_unix_ts(path: Path) -> float | None:
    try:
        raw = path.read_text(encoding="utf-8").strip().split()
        if not raw:
            return None
        return float(raw[0])
    except (OSError, ValueError):
        return None


def write_unix_ts(path: Path, ts: float | None = None) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{ts if ts is not None else time.time():.3f}\n", encoding="utf-8")
    except OSError:
        return


def shell_inflight_active(home) -> bool:
    return read_shell_inflight(home) is not None


def set_shell_inflight(home, job_id: str, *, started_ts: float | None = None) -> None:
    jid = (job_id or "").strip().lower()
    if not jid:
        clear_shell_inflight(home)
        return
    try:
        p = _home_path(home, SHELL_INFLIGHT_NAME)
        p.parent.mkdir(parents=True, exist_ok=True)
        ts = started_ts if started_ts is not None else time.time()
        p.write_text(f"{jid} {ts:.3f}\n", encoding="utf-8")
    except OSError:
        return


def read_shell_inflight(home) -> tuple[str, float] | None:
    """Return (job_id, started_unix_ts) or None when idle."""
    p = _home_path(home, SHELL_INFLIGHT_NAME)
    if not p.is_file():
        return None
    try:
        parts = p.read_text(encoding="utf-8").strip().split()
        if not parts:
            return None
        jid = parts[0].strip().lower()
        if not jid:
            return None
        if len(parts) >= 2:
            try:
                return jid, float(parts[1])
            except ValueError:
                pass
        try:
            return jid, float(p.stat().st_mtime)
        except OSError:
            return jid, time.time()
    except OSError:
        return None


def shell_inflight_age_s(home, now: float | None = None) -> float | None:
    row = read_shell_inflight(home)
    if row is None:
        return None
    base = now if now is not None else time.time()
    return base - row[1]


def clear_shell_inflight(home) -> None:
    try:
        p = _home_path(home, SHELL_INFLIGHT_NAME)
        if p.is_file():
            p.unlink()
    except OSError:
        return


def touch_cmd_heartbeat(home) -> None:
    write_unix_ts(_home_path(home, CMD_HEARTBEAT_NAME))


def cmd_heartbeat_age_s(home, now: float | None = None) -> float | None:
    p = _home_path(home, CMD_HEARTBEAT_NAME)
    if not p.is_file():
        return None
    ts = read_unix_ts(p)
    if ts is None:
        return None
    return (now if now is not None else time.time()) - ts


def cooldown_active(home, now: float | None = None) -> bool:
    p = _home_path(home, COOLDOWN_NAME)
    if not p.is_file():
        return False
    until = read_unix_ts(p)
    if until is None:
        return False
    return until > (now if now is not None else time.time())


def set_cooldown(home, seconds: float, now: float | None = None) -> None:
    base = now if now is not None else time.time()
    write_unix_ts(_home_path(home, COOLDOWN_NAME), base + max(0.0, seconds))


def append_watchdog_log(home, line: str) -> None:
    text = (line or "").rstrip()
    if not text:
        return
    try:
        p = _home_path(home, LOG_NAME)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
    except OSError:
        return