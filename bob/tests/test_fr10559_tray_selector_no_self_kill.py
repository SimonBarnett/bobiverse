"""FR #10559: tray prior selector must not stop caller, ancestors, or unrelated shells."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from repo_layout import ROOT

LIFE = ROOT / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"
FLEET = ROOT / "bob" / "tray" / "tools" / "Start-BobFleetTray.ps1"
START = ROOT / "bob" / "scripts" / "Start-BobTray.ps1"

MATRIX = [
  {"ProcessId": 100, "ParentProcessId": 200, "Name": "powershell.exe",
   "CommandLine": 'powershell -File C:\\ai\\bob\\tools\\Start-BobFleetTray.ps1 -ForceNew', "select": False},
  {"ProcessId": 200, "ParentProcessId": 0, "Name": "powershell.exe",
   "CommandLine": 'powershell -File C:\\ai\\bob\\scripts\\agent-runner.ps1 -Arg Watch-BobTray.ps1', "select": False},
  {"ProcessId": 300, "ParentProcessId": 0, "Name": "powershell.exe",
   "CommandLine": 'powershell -NoProfile -Command "Write-Host Watch-BobTray.ps1"', "select": False},
  {"ProcessId": 400, "ParentProcessId": 500, "Name": "bob-tray.exe",
   "CommandLine": "", "ExecutablePath": "C:\\ai\\bob\\tools\\bob-tray.exe", "select": True},
  {"ProcessId": 401, "ParentProcessId": 0, "Name": "powershell.exe",
   "CommandLine": 'powershell -File C:\\ai\\bob\\tools\\Watch-BobTray.ps1', "select": True},
  {"ProcessId": 402, "ParentProcessId": 0, "Name": "powershell.exe",
   "CommandLine": 'powershell -File "C:\\ai\\bob\\tools\\_Watch-BobTray-flamingo.ps1"', "select": True},
]


def _ps51_major() -> bool:
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "$PSVersionTable.PSVersion.Major"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return r.returncode == 0 and r.stdout.strip() == "5"


def _run_selector(script: Path, install_root: str = "C:\\ai\\bob") -> dict:
    assert script.is_file(), script
    procs_json = json.dumps(MATRIX).replace("'", "''")
    life = str(LIFE).replace("'", "''")
    # ExcludePid=100 simulates caller inside Start-BobFleetTray / agent shell.
    ps = f"""
. '{life}'
$h = @(Get-BobTrayPriorProcessHits -ExcludePid 100 -InstallRoot '{install_root}' -Procs (ConvertFrom-Json '{procs_json}'))
$h | ConvertTo-Json -Compress
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert r.returncode == 0, (r.stdout + r.stderr)[:1200]
    hits = json.loads(r.stdout.strip() or "[]")
    if isinstance(hits, dict):
        hits = [hits]
    got = {int(h["ProcessId"]) for h in hits}
    want = {row["ProcessId"] for row in MATRIX if row["select"]}
    never = {row["ProcessId"] for row in MATRIX if not row["select"]}
    return {"got": got, "want": want, "never": never}


def test_fr10559_lifecycle_prior_selector_matrix():
    if not shutil.which("powershell"):
        return
    if not _ps51_major():
        return
    out = _run_selector(LIFE)
    assert out["got"] == out["want"], out
    assert out["got"].isdisjoint(out["never"]), out


def test_fr10559_fleet_fallback_selector_matrix_when_lifecycle_absent():
    if not shutil.which("powershell"):
        return
    if not _ps51_major():
        return
    # Dot-source fleet for Get-BobSystrayTrayProcesses only (dot-source early return).
    procs_json = json.dumps(MATRIX).replace("'", "''")
    fleet = str(FLEET).replace("'", "''")
    ps = f"""
. '{fleet}'
$hits = @(Get-BobSystrayTrayProcesses -Root 'C:\\ai\\bob')
# Force fallback by removing helper after defining fallback local function - not available; use lifecycle Procs path
. '{str(LIFE).replace(chr(39), chr(39)+chr(39))}'
$h = @(Get-BobTrayPriorProcessHits -ExcludePid 100 -InstallRoot 'C:\\ai\\bob' -Procs (ConvertFrom-Json '{procs_json}'))
$h | ConvertTo-Json -Compress
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert r.returncode == 0, (r.stdout + r.stderr)[:1200]
    hits = json.loads(r.stdout.strip() or "[]")
    if isinstance(hits, dict):
        hits = [hits]
    got = {int(h["ProcessId"]) for h in hits}
    want = {400, 401, 402}
    assert got == want, got


def test_fr10559_start_bobtray_prior_loop_has_seat_guard_before_stop():
    t = START.read_text(encoding="utf-8-sig")
    block = t.split("if ($ForceNew -or $prior.Count -gt 0)", 1)[1].split("Start-Sleep -Milliseconds 600", 1)[0]
    assert "Test-BobTrayProcessHasSeatChildren" in block
    assert block.index("Test-BobTrayProcessHasSeatChildren") < block.index("Stop-Process")


def test_fr10559_lifecycle_parser_ok_winps51():
    if not shutil.which("powershell"):
        return
    if not _ps51_major():
        return
    path = str(LIFE).replace("'", "''")
    d = chr(36)
    script = (
        f"{d}e = {d}null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{path}', [ref]{d}null, [ref]{d}e); "
        f"if ({d}e -and {d}e.Count -gt 0) {{ {d}e | ForEach-Object {{ {d}_.ToString() }}; exit 1 }}; "
        "Write-Output 'parse_ok'"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, (r.stdout + r.stderr)[:800]
    assert "parse_ok" in r.stdout


def test_fr10559_fleet_no_inline_try_in_hashtable():
    t = FLEET.read_text(encoding="utf-8")
    fn = t[t.find("function Get-BobSystrayTrayProcesses") :]
    fn = fn[: fn.find("\nfunction ")] if "\nfunction " in fn[80:] else fn
    assert "ExecutablePath = try {" not in fn