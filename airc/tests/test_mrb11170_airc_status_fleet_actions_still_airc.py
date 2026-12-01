"""MRB #11170 pin: operator status -> AircNet; fleet lifecycle stays on Python Airc."""
from __future__ import annotations

from repo_layout import ROOT

CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"


def _read() -> str:
    return CTRL.read_text(encoding="utf-8")


def test_mrb11170_status_block_uses_qname_not_fleet_in_switch():
    t = _read()
    status = t[t.index("    'status' {") : t.index("    'start' {")]
    assert "$qName" in status
    assert "AircDotNetStatusServiceName" in status
    start = t[t.index("    'start' {") : t.index("    'stop' {")]
    assert "Invoke-AircServiceControlAction" in start
    assert "AircDotNetStatusServiceName" not in start


def test_mrb11170_control_action_dry_run_pins_fleet_service_name():
    t = _read()
    fn = t[t.index("function Invoke-AircServiceControlAction") : t.index("function Invoke-AircServiceControlSelfTest")]
    assert "$ServiceName" in fn
    assert "AircDotNetStatusServiceName" not in fn
    assert "dry-run {0} {1}" in fn


def test_mrb11170_fleet_actions_target_python_airc():
    t = _read()
    action = t[t.index("function Invoke-AircServiceControlAction") : t.index("function Invoke-AircServiceControlSelfTest")]
    assert "-Name $ServiceName" in action or "Name $ServiceName" in action
    assert "AircDotNetStatusServiceName" not in action


def test_mrb11170_restart_poll_uses_fleet_service_name():
    t = _read()
    restart = t[t.index("    'restart' {") : t.index("    default {")]
    assert "Get-AircServiceState" in restart
    assert "-Name $AircDotNetStatusServiceName" not in restart