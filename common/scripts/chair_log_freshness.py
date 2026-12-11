# -*- coding: utf-8 -*-
"""FR #9900: chair log freshness distinct from HTTP /health ok.

Walrus class (FR #8781): /health ok=true while NSSM stdout.log last-write is
stale. Digest write freshness does not prove AppStdout progress.

FR #9871: cmd-trace stale while stdout/GIT announce stays fresh is a
command-pump stall (distinct from both-logs-stale FR #9900).
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

# 30 minutes: same ballpark as stuck-sweep / digest stale cues.
DEFAULT_MAX_AGE_SEC = 30 * 60


def progress_max_age_s(env: dict | None = None) -> float:
    env = os.environ if env is None else env
    raw = (env.get("BOB_CHAIR_PROGRESS_MAX_AGE_S") or "").strip()
    if raw:
        try:
            v = float(raw)
            if v > 0:
                return v
        except ValueError:
            pass
    return float(DEFAULT_MAX_AGE_SEC)


def file_mtime_age_s(path: Path, *, now: float | None = None) -> float | None:
    """Seconds since mtime, or None if missing/unreadable."""
    try:
        if not path.is_file():
            return None
        mtime = path.stat().st_mtime
    except OSError:
        return None
    return float((time.time() if now is None else now) - mtime)


def candidate_install_roots(home: Path | None = None, env: dict | None = None) -> list[Path]:
    env = os.environ if env is None else env
    out: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path | None) -> None:
        if p is None:
            return
        try:
            key = str(p.resolve()).lower()
        except OSError:
            key = str(p).lower()
        if key in seen:
            return
        seen.add(key)
        out.append(p)

    for key in ("BOB_INSTALL_ROOT", "BOB_JEEVES_INSTALL", "BOB_TRAY_INSTALL_ROOT"):
        raw = (env.get(key) or "").strip()
        if raw:
            _add(Path(raw))
    # Chair home sibling: <ai>/jeeves when home is under <ai>/jeeves or ~/.jeeves
    if home is not None:
        try:
            parent = home.resolve().parent
        except OSError:
            parent = home.parent
        _add(parent)
        if parent.name.lower() in (".jeeves", "home"):
            _add(parent.parent)
            _add(parent.parent / "jeeves")
    for cand in (Path(r"C:\ai\jeeves"), Path(r"D:\ai\jeeves")):
        if cand.is_dir():
            _add(cand)
    return out


def log_paths(home: Path, *, install_roots: list[Path] | None = None) -> dict[str, Path]:
    """Named log paths: stdout (NSSM), cmd_trace (chair home)."""
    roots = install_roots if install_roots is not None else candidate_install_roots(home)
    stdout = None
    for root in roots:
        p = root / "logs" / "stdout.log"
        if p.is_file() or stdout is None:
            stdout = p
            if p.is_file():
                break
    return {
        "stdout": stdout or (roots[0] / "logs" / "stdout.log" if roots else home / "logs" / "stdout.log"),
        "cmd_trace": home / "cmd-trace.log",
    }


def progress_snapshot(
    home: Path,
    *,
    now: float | None = None,
    max_age_s: float | None = None,
    install_roots: list[Path] | None = None,
    env: dict | None = None,
) -> dict[str, Any]:
    """Return ages + progress_ok for /health and the chair_progress monitor.

    progress_ok is True when at least one present log is within max_age_s.
    Missing all logs => progress_ok True with soft note (cannot measure).
    """
    now_f = float(time.time() if now is None else now)
    max_age = float(progress_max_age_s(env) if max_age_s is None else max_age_s)
    paths = log_paths(home, install_roots=install_roots)
    ages: dict[str, float | None] = {}
    present = 0
    fresh = 0
    for name, path in paths.items():
        age = file_mtime_age_s(path, now=now_f)
        ages[f"{name}_age_s"] = None if age is None else round(age, 3)
        ages[f"{name}_path"] = str(path)
        if age is None:
            continue
        present += 1
        if age <= max_age:
            fresh += 1
    if present == 0:
        progress_ok = True
        reason = "no_log_files"
    elif fresh > 0:
        progress_ok = True
        reason = "fresh"
    else:
        progress_ok = False
        reason = "stale_logs"
    return {
        "progress_ok": progress_ok,
        "progress_reason": reason,
        "progress_max_age_s": max_age,
        "progress_present": present,
        "progress_fresh": fresh,
        **ages,
    }


# FR #9871: cmd-trace frozen while GIT/stdout announce continues.
DEFAULT_CMD_TRACE_STALL_SEC = 120.0
STALL_FINGERPRINT = 'cmd_trace_stall'
STALL_STAMP_NAME = 'cmd-trace-stall.json'


def cmd_trace_stall_max_age_s(env: dict | None = None) -> float:
    env = os.environ if env is None else env
    raw = (env.get('BOB_CMD_TRACE_STALL_S') or env.get('BOB_CMD_TRACE_MUTE_S') or '').strip()
    if raw:
        try:
            v = float(raw)
            if v > 0:
                return v
        except ValueError:
            pass
    return float(DEFAULT_CMD_TRACE_STALL_SEC)


def cmd_trace_stall_snapshot(
    home: Path,
    *,
    now: float | None = None,
    max_age_s: float | None = None,
    install_roots: list[Path] | None = None,
    env: dict | None = None,
) -> dict[str, Any]:
    """Detect cmd-trace stall while stdout (GIT announce path) stays fresh.

    FR #9900 progress_ok is True when *either* log is fresh, so the #9871 class
    (stdout fresh, cmd-trace frozen) hides under progress_ok. This snapshot
    fails closed on that differential.
    """
    now_f = float(time.time() if now is None else now)
    max_age = float(cmd_trace_stall_max_age_s(env) if max_age_s is None else max_age_s)
    paths = log_paths(home, install_roots=install_roots)
    stdout_age = file_mtime_age_s(paths['stdout'], now=now_f)
    cmd_age = file_mtime_age_s(paths['cmd_trace'], now=now_f)
    out: dict[str, Any] = {
        'stalled': False,
        'fingerprint': '',
        'reason': 'ok',
        'max_age_s': max_age,
        'stdout_age_s': None if stdout_age is None else round(stdout_age, 3),
        'cmd_trace_age_s': None if cmd_age is None else round(cmd_age, 3),
        'stdout_path': str(paths['stdout']),
        'cmd_trace_path': str(paths['cmd_trace']),
        'heal': 'shop_wire_or_chair_recycle',
        'require_machine_live': 'walrus',
    }
    cmd_stale = cmd_age is None or cmd_age > max_age
    stdout_fresh = stdout_age is not None and stdout_age <= max_age
    if cmd_stale and stdout_fresh:
        out['stalled'] = True
        out['fingerprint'] = STALL_FINGERPRINT
        if cmd_age is None:
            out['reason'] = 'cmd_trace_missing_stdout_fresh'
        else:
            out['reason'] = 'cmd_trace_stale_stdout_fresh'
        return out
    if not cmd_stale:
        out['reason'] = 'cmd_fresh'
        return out
    if stdout_age is None:
        out['reason'] = 'no_stdout'
        return out
    out['reason'] = 'both_stale_or_stdout_stale'
    return out


def write_stall_fingerprint(home: Path, snap: dict[str, Any] | None = None) -> Path:
    """Persist stall fingerprint under chair home for heal / overlay (FR #9871)."""
    import json

    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / STALL_STAMP_NAME
    doc = dict(snap or {})
    doc.setdefault('fingerprint', STALL_FINGERPRINT)
    doc['written_at'] = time.time()
    path.write_text(json.dumps(doc, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    return path


# FR #14342: Jeeves chair outbox.txt.pos frozen while body grows (shop-wire no-op).
OUTBOX_POS_STALL_FINGERPRINT = "outbox_pos_stall"
OUTBOX_POS_STALL_STAMP = "outbox-pos-stall.json"


def chair_outbox_path(home: Path, env: dict | None = None) -> Path:
    """Resolve live Jeeves/chair outbox (BOB_CHAIR_OUTBOX or ``home/outbox.txt``)."""
    env = os.environ if env is None else env
    raw = (
        env.get("BOB_CHAIR_OUTBOX")
        or env.get("JEEVES_OUTBOX")
        or ""
    ).strip()
    if raw:
        return Path(raw).expanduser()
    return Path(home) / "outbox.txt"


def outbox_pos_stall_snapshot(
    home: Path,
    *,
    now: float | None = None,
    env: dict | None = None,
) -> dict[str, Any]:
    """Detect chair outbox drain stall (pending bytes, stale ``*.pos`` mtime)."""
    import irc_agent

    home = Path(home)
    outbox = chair_outbox_path(home, env=env)
    now_f = float(time.time() if now is None else now)
    pending = irc_agent.outbox_pending_bytes(outbox)
    pos = irc_agent.load_outbox_pos(outbox)
    stall_s = irc_agent.outbox_cursor_stall_s(outbox, now=now_f)
    stalled = irc_agent.outbox_stall_detected(outbox, now=now_f)
    out: dict[str, Any] = {
        "stalled": stalled,
        "fingerprint": OUTBOX_POS_STALL_FINGERPRINT if stalled else "",
        "reason": "ok",
        "outbox": str(outbox),
        "pos": pos,
        "pending_bytes": pending,
        "pos_stale_s": None if stall_s is None else round(stall_s, 3),
        "threshold_s": irc_agent.outbox_stall_threshold_s(env),
        "heal": "watch_outbox_stall_or_ircjeeves_restart",
        "require_machine_live": "walrus",
    }
    if not outbox.is_file():
        out["reason"] = "outbox_missing"
        return out
    if pending <= 0:
        out["reason"] = "no_pending"
        return out
    if not stalled:
        out["reason"] = "pos_fresh"
        return out
    out["reason"] = "pos_stale_pending"
    return out


def write_outbox_pos_stall_fingerprint(home: Path, snap: dict[str, Any] | None = None) -> Path:
    """Persist outbox-pos stall fingerprint under chair home (FR #14342)."""
    import json

    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / OUTBOX_POS_STALL_STAMP
    doc = dict(snap or {})
    doc.setdefault("fingerprint", OUTBOX_POS_STALL_FINGERPRINT)
    doc["written_at"] = time.time()
    path.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return path
