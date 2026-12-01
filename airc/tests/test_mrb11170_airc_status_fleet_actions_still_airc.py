"""MRB #11170: hostile pin — fleet start/stop stay on Python Airc, not AircNet."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"


def test_mrb11170_status_block_uses_qname_not_fleet_in_switch():
    t = CTRL.read_text(encoding="utf-8")
    status = t[t.index("    'status' {") : t.index("    'start' {")]
    assert "$qName" in status
    assert "AircDotNetStatusServiceName" in status
    start = t[t.index("    'start' {") : t.index("    'stop' {")]
    assert "Invoke-AircServiceControlAction" in start
    assert "AircDotNetStatusServiceName" not in start


def test_mrb11170_control_action_dry_run_pins_fleet_service_name():
    t = CTRL.read_text(encoding="utf-8")
    fn = t[t.index("function Invoke-AircServiceControlAction") : t.index("function Invoke-AircServiceControlSelfTest")]
    assert "$ServiceName" in fn
    assert "AircDotNetStatusServiceName" not in fn
    assert 'dry-run {0} {1}' in fn