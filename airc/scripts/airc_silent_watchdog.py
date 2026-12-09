"""FR #14171: detect a Running but silent Airc console; stop/start via sc.exe as SYSTEM.

The MSI registers ``airc-watchdog.exe --tick`` on a short cadence. This module is
unit-tested; the frozen binary is a thin wrapper.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from airc_watchdog_stamp import (
    append_watchdog_log,
    cmd_heartbeat_age_s,
    cooldown_active,
    set_cooldown,
    shell_inflight_active,
    shell_inflight_age_s,
)

DISCONNECT_MARKERS = re.compile(
    r"(?i)session-err|force_reconnect|disconnected|never-registered round",
)
CONNECTED_MARKER = re.compile(r"(?i)INFO connected\b")


@dataclass(frozen=True)
class WatchdogConfig:
    service_name: str = "Airc"
    silent_threshold_s: float = 600.0
    cooldown_s: float = 900.0
    irc_log_stale_s: float = 300.0
    stop_wait_s: float = 120.0
    # FR #14231: shell stuck without DONE (class apidev Get-Content) must not block heal forever.
    shell_stall_s: float = 150.0


@dataclass
class ServiceState:
    state: str
    exit_code: int = 0
    output: str = ""


ScQueryFn = Callable[[str], ServiceState]
ScVerbFn = Callable[[str, str], ServiceState]
ProcessAliveFn = Callable[[], bool]
NowFn = Callable[[], float]


def resolve_console_log(home: Path, install_root: Path | None = None) -> Path | None:
    env_log = (os.environ.get("AIRC_LOG_FILE") or "").strip()
    candidates = []
    if env_log:
        candidates.append(Path(env_log))
    candidates.extend(
        [
            home / "airc-console.log",
            home / "logs" / "airc-console.log",
            home / "console.log",
        ]
    )
    if install_root is not None:
        candidates.append(install_root / "logs" / "airc-console.log")
    for c in candidates:
        if c.is_file():
            return c
    return None


def irc_session_stale(log_text: str, *, now: float, stale_s: float) -> bool:
    """True when log shows the IRC session is down/stuck while the process may still run."""
    lines = [ln for ln in (log_text or "").splitlines() if ln.strip()]
    if not lines:
        return True
    tail = lines[-80:]
    last_connected_idx = -1
    for i, ln in enumerate(tail):
        if CONNECTED_MARKER.search(ln):
            last_connected_idx = i
    recent = tail[last_connected_idx + 1 :] if last_connected_idx >= 0 else tail
    if last_connected_idx < 0:
        # Never saw a connect line in the tail — treat as stale if log itself is old.
        return True
    for ln in recent:
        if DISCONNECT_MARKERS.search(ln):
            return True
    # Connected recently in tail with no disconnect markers.
    return False


def log_mtime_age_s(path: Path | None, now: float) -> float | None:
    if path is None or not path.is_file():
        return None
    try:
        return now - path.stat().st_mtime
    except OSError:
        return None


def evaluate_failure(
    *,
    cfg: WatchdogConfig,
    home: Path,
    console_log: Path | None,
    service: ServiceState,
    process_alive: bool,
    now: float,
) -> tuple[bool, str]:
    state = (service.state or "").upper()
    if state != "RUNNING":
        return False, "service-not-running"
    if not process_alive:
        return False, "process-not-alive"
    if cooldown_active(home, now):
        return False, "cooldown"
    if shell_inflight_active(home):
        inflight_age = shell_inflight_age_s(home, now)
        if inflight_age is not None and inflight_age >= cfg.shell_stall_s:
            return True, f"shell-inflight-stale age_s={inflight_age:.0f}"
        return False, "shell-inflight"
    hb_age = cmd_heartbeat_age_s(home, now)
    if hb_age is not None and hb_age >= cfg.silent_threshold_s:
        return True, f"cmd-heartbeat-stale age_s={hb_age:.0f}"
    log_age = log_mtime_age_s(console_log, now)
    log_body = ""
    if console_log and console_log.is_file():
        try:
            log_body = console_log.read_text(encoding="utf-8", errors="replace")[-12000:]
        except OSError:
            log_body = ""
    if log_age is not None and log_age >= cfg.irc_log_stale_s and irc_session_stale(
        log_body, now=now, stale_s=cfg.irc_log_stale_s
    ):
        return True, f"irc-session-stale log_age_s={log_age:.0f}"
    return False, "ok"


def run_sc_query(service_name: str) -> ServiceState:
    sc = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "sc.exe")
    proc = subprocess.run(
        [sc, "query", service_name],
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    state = "UNKNOWN"
    if re.search(r"(?i)\b1060\b|does not exist", out):
        state = "MISSING"
    elif re.search(r"(?i)access is denied", out):
        state = "ACCESS_DENIED"
    else:
        m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", out, re.I)
        if m:
            state = m.group(1).upper()
    return ServiceState(state=state, exit_code=proc.returncode, output=out)


def run_sc_verb(service_name: str, verb: str) -> ServiceState:
    sc = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "sc.exe")
    proc = subprocess.run(
        [sc, verb, service_name],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    state = "UNKNOWN"
    m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", out, re.I)
    if m:
        state = m.group(1).upper()
    return ServiceState(state=state, exit_code=proc.returncode, output=out)


def wait_service_stopped(
    service_name: str,
    *,
    timeout_s: float,
    query_fn: ScQueryFn | None = None,
    sleep_fn: Callable[[float], None] | None = None,
) -> bool:
    q = query_fn or run_sc_query
    sleep = sleep_fn or time.sleep
    deadline = time.time() + max(1.0, timeout_s)
    while time.time() < deadline:
        st = q(service_name)
        if st.state in {"STOPPED", "MISSING"}:
            return True
        if st.state == "STOP_PENDING":
            sleep(2.0)
            continue
        sleep(1.0)
    return q(service_name).state in {"STOPPED", "MISSING"}


def restart_airc_service(
    cfg: WatchdogConfig,
    *,
    home: Path,
    reason: str,
    query_fn: ScQueryFn | None = None,
    verb_fn: ScVerbFn | None = None,
    now_fn: NowFn | None = None,
) -> dict:
    q = query_fn or run_sc_query
    v = verb_fn or run_sc_verb
    now = (now_fn or time.time)()
    append_watchdog_log(home, f"INFO watchdog-restart-begin reason={reason}")
    stop = v(cfg.service_name, "stop")
    if stop.exit_code not in {0, 1062} and not re.search(
        r"(?i)not started|1062", stop.output
    ):
        append_watchdog_log(
            home,
            f"WARN watchdog-stop exit={stop.exit_code} state={stop.state}",
        )
        return {"ok": False, "phase": "stop", "exit_code": stop.exit_code}
    if not wait_service_stopped(cfg.service_name, timeout_s=cfg.stop_wait_s, query_fn=q):
        append_watchdog_log(home, "WARN watchdog-stop timeout STOP_PENDING")
        return {"ok": False, "phase": "stop-wait"}
    start = v(cfg.service_name, "start")
    if start.exit_code not in {0, 1056} and not re.search(
        r"(?i)already running|1056", start.output
    ):
        append_watchdog_log(
            home,
            f"WARN watchdog-start exit={start.exit_code} state={start.state}",
        )
        return {"ok": False, "phase": "start", "exit_code": start.exit_code}
    set_cooldown(home, cfg.cooldown_s, now)
    append_watchdog_log(
        home,
        f"INFO watchdog-restart-done cooldown_s={cfg.cooldown_s:.0f} reason={reason}",
    )
    return {"ok": True, "reason": reason, "cooldown_s": cfg.cooldown_s}


def default_process_alive() -> bool:
    try:
        proc = subprocess.run(
            [
                "tasklist",
                "/FI",
                "IMAGENAME eq airc.exe",
                "/FO",
                "CSV",
                "/NH",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return "airc.exe" in (proc.stdout or "").lower()
    except (OSError, subprocess.SubprocessError):
        return False


def tick(
    *,
    home: Path,
    install_root: Path | None = None,
    cfg: WatchdogConfig | None = None,
    query_fn: ScQueryFn | None = None,
    verb_fn: ScVerbFn | None = None,
    process_alive_fn: ProcessAliveFn | None = None,
    now_fn: NowFn | None = None,
    dry_run: bool = False,
) -> dict:
    cfg = cfg or WatchdogConfig()
    now = (now_fn or time.time)()
    console_log = resolve_console_log(home, install_root)
    service = (query_fn or run_sc_query)(cfg.service_name)
    alive = (process_alive_fn or default_process_alive)()
    need, why = evaluate_failure(
        cfg=cfg,
        home=home,
        console_log=console_log,
        service=service,
        process_alive=alive,
        now=now,
    )
    out = {
        "action": "none",
        "why": why,
        "service": service.state,
        "process_alive": alive,
    }
    if not need:
        return out
    out["action"] = "restart"
    if dry_run:
        out["dry_run"] = True
        return out
    out.update(
        restart_airc_service(
            cfg, home=home, reason=why, query_fn=query_fn, verb_fn=verb_fn, now_fn=now_fn
        )
    )
    return out


def load_config_from_env() -> WatchdogConfig:
    def _f(key: str, default: float) -> float:
        raw = (os.environ.get(key) or "").strip()
        if not raw:
            return default
        try:
            return float(raw)
        except ValueError:
            return default

    svc = (os.environ.get("AIRC_WATCHDOG_SERVICE") or "Airc").strip() or "Airc"
    return WatchdogConfig(
        service_name=svc,
        silent_threshold_s=_f("AIRC_WATCHDOG_SILENT_S", 600.0),
        cooldown_s=_f("AIRC_WATCHDOG_COOLDOWN_S", 900.0),
        irc_log_stale_s=_f("AIRC_WATCHDOG_IRC_STALE_S", 300.0),
        stop_wait_s=_f("AIRC_WATCHDOG_STOP_WAIT_S", 120.0),
        shell_stall_s=_f("AIRC_WATCHDOG_SHELL_STALL_S", 150.0),
    )