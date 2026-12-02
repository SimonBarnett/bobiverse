"""FR #10482: tray and bob-worker health CIM queries must time out (max 5s)."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

CIM_HEALTH = ROOT / "bob" / "tray" / "src" / "Private" / "Get-BobiverseCimHealth.ps1"
STALL = ROOT / "bob" / "tray" / "src" / "Private" / "Get-BobStallAlerts.ps1"
WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
START_WORKER = ROOT / "bob" / "tray" / "tools" / "BobTrayStartWorker.ps1"
ENSURE = ROOT / "bob" / "scripts" / "Ensure-BobWorkerSeats.ps1"
WORKER_CIM = ROOT / "bob" / "scripts" / "Invoke-BobWorkerHealthCim.ps1"
WORKER_PY = ROOT / "bob" / "scripts" / "bob_worker.py"
PSD1 = ROOT / "bob" / "tray" / "src" / "BobBridge.psd1"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr10482_cim_health_helpers_pin_operation_timeout():
    t = _text(CIM_HEALTH)
    assert "FR #10482" in t
    for cls in ("Win32_OperatingSystem", "Win32_Processor", "Win32_Process"):
        assert cls in t
    assert "-OperationTimeoutSec" in t
    assert "Math]::Min(5," in t


def test_fr10482_exports_in_bobbridge():
    psd1 = _text(PSD1)
    for fn in (
        "Get-BobWorkerSeatHealthCimSnapshot",
        "Get-BobWin32OperatingSystemTimed",
        "Get-BobWin32ProcessorTimed",
        "Get-BobWin32ProcessFilteredTimed",
    ):
        assert fn in psd1


def test_fr10482_stall_alerts_process_rows_cap_five_seconds():
    t = _text(STALL)
    assert re.search(r"Get-BobWin32ProcessRows -TimeoutSec 5", t)
    assert "Math]::Min(5," in t


def test_fr10482_watch_tray_no_bare_cim_in_health_probes():
    w = _text(WATCH)
    for fn in ("Test-JobsWatcherUp", "Test-IrcAgentUp", "Test-BobiverseWatcherUp"):
        start = w.index(f"function {fn}")
        end = w.index("function ", start + 10)
        body = w[start:end]
        assert "Get-BobWin32ProcessRows -TimeoutSec 5" in body or "Get-BobWin32ProcessFilteredTimed" in body
        live = [
            ln
            for ln in body.splitlines()
            if "Get-CimInstance Win32_Process" in ln and not ln.lstrip().startswith("#")
        ]
        assert live == [], live


def test_fr10482_start_worker_health_uses_timed_process_query():
    t = _text(START_WORKER)
    fn = t.split("function Get-BobTrayWorkerProcessRowsHealth", 1)[1].split("function ", 1)[0]
    assert "OperationTimeoutSec 5" in fn
    assert "Get-BobWin32ProcessFilteredTimed" in fn


def test_fr10482_ensure_bob_worker_seats_cim_cap():
    t = _text(ENSURE)
    assert "OperationTimeoutSec 5" in t
    assert "Get-BobTrayWorkerProcessRowsHealth" in t


def test_fr10482_worker_health_script_exists():
    t = _text(WORKER_CIM)
    assert "Get-BobWorkerSeatHealthCimSnapshot" in t
    assert "Win32_OperatingSystem" in t or "OperationTimeoutSec" in t


def test_fr10482_bob_worker_opencode_watchdog_cim_timeout():
    py = _text(WORKER_PY)
    for snippet in (
        "Get-CimInstance Win32_Process -OperationTimeoutSec 5",
        "-OperationTimeoutSec 5 -ErrorAction SilentlyContinue; if ($p)",
    ):
        assert snippet in py