"""FR #14415: Agents > Hours and Start Menu shortcut use vendored HoursAgent.exe clock icon."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
CS = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
FIXTURE_EXE = REPO / "bob" / "tests" / "fixtures" / "HoursAgent.exe"
WIN = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"), reason="needs Windows PowerShell")

HOURS_VENDOR = r"vendor\hours\HoursAgent.exe"
HOURS_EXE_NAME = "HoursAgent.exe"


def _function_body(text: str, name: str, *, ps: bool) -> str:
    if ps:
        pat = rf"(?s)function {re.escape(name)} \{{(.*?)\nfunction "
        m = re.search(pat, text)
        if m:
            return m.group(1)
        m = re.search(rf"(?s)function {re.escape(name)} \{{(.*)\z", text)
        return m.group(1) if m else ""
    pat = rf"(?s)void {re.escape(name)}\(\)\s*\{{(.*?)\n\s*void "
    m = re.search(pat, text)
    if m:
        return m.group(1)
    m = re.search(rf"(?s)void {re.escape(name)}\(\)\s*\{{(.*)\z", text)
    return m.group(1) if m else ""


def test_hours_agents_menu_row_present():
    watch = WATCH.read_text(encoding="utf-8-sig")
    cs = CS.read_text(encoding="utf-8-sig")
    assert "$miHours = New-Object System.Windows.Forms.ToolStripMenuItem('Hours')" in watch
    assert "[void]$miAgents.DropDownItems.Add($miHours)" in watch
    assert 'ToolStripMenuItem miHours = new ToolStripMenuItem("Hours");' in cs
    assert "miAgents.DropDownItems.Add(miHours);" in cs


def test_hours_launch_uses_vendor_exe_not_priority_ico():
    watch = WATCH.read_text(encoding="utf-8-sig")
    cs = CS.read_text(encoding="utf-8-sig")
    ps_body = _function_body(watch, "Start-BobTrayHoursExe", ps=True)
    cs_body = _function_body(cs, "StartHoursExe", ps=False)
    assert HOURS_VENDOR in ps_body or "vendor\\hours\\HoursAgent.exe" in ps_body
    assert HOURS_EXE_NAME in ps_body
    assert "PriorityAgent" not in ps_body
    assert "priority.ico" not in ps_body.lower()

    assert HOURS_EXE_NAME in cs_body
    assert "priority.ico" not in cs_body.lower()

    hours_icon_block = watch.split("$miHours = New-Object", 1)[1].split("[void]$miAgents.DropDownItems.Add($miHours)", 1)[0]
    assert "ExtractAssociatedIcon" in hours_icon_block
    assert "HoursAgent.exe" in hours_icon_block
    assert "priority\\priority.ico" not in hours_icon_block
    assert "assets\\priority.ico" not in hours_icon_block


def test_hours_startmenu_spec_uses_embedded_exe_icon():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "Add-Spec 'Hours'" in text
    assert HOURS_VENDOR in text
    hours_chunk = text.split("Add-Spec 'Hours'", 1)[1].split("Add-Spec", 1)[0]
    assert "HoursAgent.exe" in hours_chunk
    assert "priority.ico" not in hours_chunk.lower()
    assert "$hoursIcoLoc" in text or "HoursAgent.exe,0" in text


@WIN
def test_hours_shortcut_spec_target_and_icon(tmp_path: Path):
    assert FIXTURE_EXE.is_file()
    bob = tmp_path / "bob"
    vendor = bob / "vendor" / "hours"
    vendor.mkdir(parents=True)
    shutil.copy(FIXTURE_EXE, vendor / HOURS_EXE_NAME)
    (bob / "scripts").mkdir(parents=True)
    (bob / "scripts" / "Start-BobTray.ps1").write_text("# stub\n", encoding="utf-8")
    ps1 = tmp_path / "spec.ps1"
    ps1.write_text(
        f"""
. "{COMMON}"
$ErrorActionPreference = 'Stop'
$s = @(Get-BobiverseShortcutSpec -Product bob -InstallRoot '{bob}' -MachineId t -IncludeTray -Icon 'C:\\x\\unused.ico')
$s | ConvertTo-Json -Compress -Depth 4
""",
        encoding="utf-8-sig",
    )
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    specs = json.loads(run.stdout)
    specs = specs if isinstance(specs, list) else [specs]
    by_name = {s["Name"]: s for s in specs}
    assert "Hours" in by_name
    assert by_name["Hours"]["Target"].lower().endswith("hoursagent.exe")
    assert "priority.ico" not in by_name["Hours"]["Icon"].lower()
    assert by_name["Hours"]["Icon"].lower().endswith("hoursagent.exe,0")


def test_hours_vendor_table_row():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "MenuLabel    = 'Hours'" in text
    assert HOURS_VENDOR in text
    assert "SimonBarnett/hours-mcp" in text