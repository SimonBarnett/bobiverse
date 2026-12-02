"""FR #11730: hidden Airc restarts during sc delete when failure actions are still set."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _remove_sc_only_body() -> str:
    native = (ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1").read_text(
        encoding="utf-8-sig"
    )
    start = native.index("function Remove-BobiverseServiceScOnly")
    return native[start : native.index("function Register-BobiverseNativeOwnProcessService", start)]


def _register_native_body() -> str:
    native = (ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1").read_text(
        encoding="utf-8-sig"
    )
    start = native.index("function Register-BobiverseNativeOwnProcessService")
    return native[start : native.index("function Register-BobiverseNativeOwnProcessServiceSelfTest", start)]


def test_clears_failure_actions_before_stop():
    body = _remove_sc_only_body()
    assert "sc.exe failure" in body
    assert 'actions= ""' in body or "actions= ''" in body or 'actions=""' in body
    stop_idx = body.index("sc.exe stop")
    fail_idx = body.index("sc.exe failure")
    assert fail_idx < stop_idx


def test_waits_for_host_process_gone_before_delete():
    body = _remove_sc_only_body()
    assert "Wait-BobiverseNativeServiceHostGone" in body
    delete_idx = body.index("sc.exe delete")
    wait_idx = body.index("Wait-BobiverseNativeServiceHostGone")
    assert wait_idx < delete_idx


def test_wait_service_gone_rejects_restarted_host():
    text = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    start = text.index("function Wait-BobiverseServiceGone")
    body = text[start : text.index("function Get-BobiverseThisMachineId", start)]
    assert "FR #11730" in body or "queryex" in body
    assert "RUNNING" in body


def test_upgrade_reconfigures_existing_service_instead_of_delete_create():
    remove = _remove_sc_only_body()
    reg = _register_native_body()
    assert "$KeepService" in remove
    assert "if ($KeepService)" in remove
    delete_idx = remove.index("sc.exe delete")
    assert remove.index("if ($KeepService)") < delete_idx
    assert "Remove-BobiverseServiceScOnly -Name $Name -KeepService" in reg
    assert "sc config" in reg
    assert "if ($existed)" in reg
    create_else = reg.index("} else {")
    assert reg.index("sc create") > create_else


def test_keep_service_returns_before_sc_delete():
    remove = _remove_sc_only_body()
    keep_return = remove.index("keeping SCM entry (FR #11730)")
    delete_idx = remove.index("sc.exe delete")
    assert keep_return < delete_idx


def test_present_uses_registry_before_state_helper():
    text = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    start = text.index("function Test-BobiverseAircFleetServicePresent")
    body = text[start : text.index("function Wait-BobiverseAircFleetServiceState", start)]
    key_idx = body.index("Test-Path -LiteralPath $key")
    state_idx = body.index("Get-BobiverseAircFleetServiceState")
    assert key_idx < state_idx
    assert "catch { return $false }" in body


def test_running_checks_host_process_before_state_helper():
    text = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    start = text.index("function Test-BobiverseAircFleetServiceRunning")
    body = text[start : text.index("function Test-BobiverseAircFleetServicePresent", start)]
    proc_idx = body.index("Get-Process -Name 'airc-service-net'")
    state_idx = body.index("Get-BobiverseAircFleetServiceState")
    assert proc_idx < state_idx
    assert "catch { return $false }" in body