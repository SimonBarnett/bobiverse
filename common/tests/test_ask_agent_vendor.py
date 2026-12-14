"""FR #14538: vendor ask-mcp AskAgent.exe, tray Agents > Ask, Start Menu shortcut."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
CS = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
FIXTURE_EXE = REPO / "bob" / "tests" / "fixtures" / "AskAgent.exe"
WIN = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"), reason="needs Windows PowerShell")

ASK_VENDOR = r"vendor\ask\AskAgent.exe"
ASK_EXE_NAME = "AskAgent.exe"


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


def test_pack_stages_ask_from_ask_mcp_release():
    pack = PACK.read_text(encoding="utf-8-sig")
    assert "SkipAskAgentExe" in pack
    assert "SimonBarnett/ask-mcp" in pack
    assert "AskAgent.exe" in pack
    assert ASK_VENDOR in pack or "vendor\\ask\\AskAgent.exe" in pack
    assert "-SkipAskAgentExe is only allowed together with -SkipMsi" in pack
    assert "FR #14538: bob MSI stage missing vendor\\ask\\AskAgent.exe" in pack


def test_vendor_table_and_copy_mirror_ask():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "MenuLabel    = 'Ask'" in text
    assert ASK_VENDOR in text
    assert "SimonBarnett/ask-mcp" in text
    assert "ask\\AskAgent.exe" in text
    assert "vendor\\ask" in text
    assert "'vendor\\ask'" in text or "vendor\\ask" in text


def test_ask_agents_menu_row_present():
    watch = WATCH.read_text(encoding="utf-8-sig")
    cs = CS.read_text(encoding="utf-8-sig")
    assert "$miAsk = New-Object System.Windows.Forms.ToolStripMenuItem('Ask')" in watch
    assert "[void]$miAgents.DropDownItems.Add($miAsk)" in watch
    assert 'ToolStripMenuItem miAsk = new ToolStripMenuItem("Ask");' in cs
    assert "miAgents.DropDownItems.Add(miAsk);" in cs


def test_ask_launch_uses_vendor_exe():
    watch = WATCH.read_text(encoding="utf-8-sig")
    cs = CS.read_text(encoding="utf-8-sig")
    ps_body = _function_body(watch, "Start-BobTrayAskExe", ps=True)
    cs_body = _function_body(cs, "StartAskExe", ps=False)
    assert ASK_VENDOR in ps_body or "vendor\\ask\\AskAgent.exe" in ps_body
    assert ASK_EXE_NAME in ps_body
    assert ASK_EXE_NAME in cs_body
    assert "PlanAgent" not in ps_body
    ask_icon_block = watch.split("$miAsk = New-Object", 1)[1].split("[void]$miAgents.DropDownItems.Add($miAsk)", 1)[0]
    assert "ExtractAssociatedIcon" in ask_icon_block
    assert "AskAgent.exe" in ask_icon_block


def test_ask_startmenu_spec_targets_vendor_exe():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "Add-Spec 'Ask'" in text
    assert ASK_VENDOR in text
    ask_chunk = text.split("Add-Spec 'Ask'", 1)[1].split("Add-Spec", 1)[0]
    assert ASK_EXE_NAME in ask_chunk


@WIN
def test_ask_shortcut_spec_target_and_icon(tmp_path: Path):
    assert FIXTURE_EXE.is_file()
    bob = tmp_path / "bob"
    vendor = bob / "vendor" / "ask"
    vendor.mkdir(parents=True)
    shutil.copy(FIXTURE_EXE, vendor / ASK_EXE_NAME)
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
    assert "Ask" in by_name
    assert by_name["Ask"]["Target"].lower().endswith("askagent.exe")
    assert by_name["Ask"]["Icon"].lower().endswith("askagent.exe,0")


def test_pack_requires_skip_msi_for_skip_ask_exe():
    pack = PACK.read_text(encoding="utf-8-sig")
    assert "if ($SkipAskAgentExe -and -not $SkipMsi)" in pack
    assert "must never ship; FR #14538" in pack