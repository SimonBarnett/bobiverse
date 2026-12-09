"""FR #14171: Airc silent watchdog detects Running-but-silent console; respects inflight/cooldown."""
from __future__ import annotations

import time
from pathlib import Path

from airc_silent_watchdog import (
    ServiceState,
    WatchdogConfig,
    evaluate_failure,
    irc_session_stale,
    restart_airc_service,
    tick,
)
from airc_watchdog_stamp import (
    clear_shell_inflight,
    set_cooldown,
    set_shell_inflight,
    touch_cmd_heartbeat,
    write_unix_ts,
)
from airc_watchdog_stamp import _home_path, CMD_HEARTBEAT_NAME, COOLDOWN_NAME

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts"


def test_fr14171_install_registers_system_watchdog_task():
    text = (INSTALL / "Register-AircSilentWatchdog.ps1").read_text(encoding="utf-8")
    assert "BobiverseAircWatchdog" in text
    assert "SYSTEM" in text
    assert "airc-watchdog.exe" in text
    inst = (INSTALL / "Install-Airc.ps1").read_text(encoding="utf-8")
    assert "Register-AircSilentWatchdog.ps1" in inst


def test_fr14171_pack_build_script_exists():
    assert (INSTALL / "Build-AircWatchdog.ps1").is_file()
    pack = (ROOT.parent / "common" / "scripts" / "Pack-BobiverseRelease.ps1").read_text(encoding="utf-8")
    assert "Build-AircWatchdog.ps1" in pack
    build_airc = (INSTALL / "Build-Airc.ps1").read_text(encoding="utf-8")
    assert "airc_watchdog_stamp" in build_airc


def test_fr14171_service_wires_shell_inflight_and_heartbeat_stamps():
    svc = (INSTALL / "airc_console_service.py").read_text(encoding="utf-8")
    assert "airc_watchdog_stamp" in svc
    assert "set_shell_inflight" in svc
    assert "touch_cmd_heartbeat" in svc


def test_fr14171_irc_session_stale_detects_disconnect_after_connect():
    log = "INFO boot\nINFO connected tls:993\nINFO session-err Connection reset\n"
    assert irc_session_stale(log, now=time.time(), stale_s=60)


def test_fr14171_irc_session_stale_ok_when_recent_connect():
    log = "INFO session-err old\nINFO connected transport=wss\nINFO ping\n"
    assert not irc_session_stale(log, now=time.time(), stale_s=60)


def test_fr14171_evaluate_failure_cmd_heartbeat_stale(tmp_path):
    cfg = WatchdogConfig(silent_threshold_s=10, irc_log_stale_s=9999)
    touch_cmd_heartbeat(tmp_path)
    old = time.time() - 100
    write_unix_ts(_home_path(tmp_path, CMD_HEARTBEAT_NAME), old)
    need, why = evaluate_failure(
        cfg=cfg,
        home=tmp_path,
        console_log=None,
        service=ServiceState(state="RUNNING"),
        process_alive=True,
        now=time.time(),
    )
    assert need
    assert "cmd-heartbeat-stale" in why


def test_fr14171_skips_restart_when_shell_inflight(tmp_path):
    cfg = WatchdogConfig(silent_threshold_s=1)
    touch_cmd_heartbeat(tmp_path)
    write_unix_ts(_home_path(tmp_path, CMD_HEARTBEAT_NAME), time.time() - 100)
    set_shell_inflight(tmp_path, "deadbeef")
    need, why = evaluate_failure(
        cfg=cfg,
        home=tmp_path,
        console_log=None,
        service=ServiceState(state="RUNNING"),
        process_alive=True,
        now=time.time(),
    )
    assert not need
    assert why == "shell-inflight"
    clear_shell_inflight(tmp_path)


def test_fr14171_skips_restart_during_cooldown(tmp_path):
    cfg = WatchdogConfig(silent_threshold_s=1, cooldown_s=600)
    set_cooldown(tmp_path, 600, time.time())
    write_unix_ts(_home_path(tmp_path, CMD_HEARTBEAT_NAME), time.time() - 100)
    need, why = evaluate_failure(
        cfg=cfg,
        home=tmp_path,
        console_log=None,
        service=ServiceState(state="RUNNING"),
        process_alive=True,
        now=time.time(),
    )
    assert not need
    assert why == "cooldown"


def test_fr14171_restart_sets_cooldown_and_logs(tmp_path):
    cfg = WatchdogConfig(cooldown_s=120, stop_wait_s=1)
    calls: list[str] = []

    def q(_name):
        return ServiceState(state="STOPPED")

    def v(_name, verb):
        calls.append(verb)
        if verb == "stop":
            return ServiceState(state="STOP_PENDING", exit_code=0)
        return ServiceState(state="RUNNING", exit_code=0)

    res = restart_airc_service(cfg, home=tmp_path, reason="test", query_fn=q, verb_fn=v)
    assert res["ok"]
    assert calls == ["stop", "start"]
    assert (tmp_path / "airc-watchdog.log").is_file()
    assert _home_path(tmp_path, COOLDOWN_NAME).is_file()


def test_fr14171_tick_dry_run_no_sc_calls(tmp_path):
    cfg = WatchdogConfig(silent_threshold_s=1)
    write_unix_ts(_home_path(tmp_path, CMD_HEARTBEAT_NAME), time.time() - 50)

    def q(_):
        return ServiceState(state="RUNNING")

    out = tick(
        home=tmp_path,
        cfg=cfg,
        query_fn=q,
        process_alive_fn=lambda: True,
        dry_run=True,
    )
    assert out["action"] == "restart"
    assert out.get("dry_run")