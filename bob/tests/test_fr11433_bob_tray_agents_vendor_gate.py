# -*- coding: utf-8 -*-
"""FR #11433: Agents menu entries must match vendored release exes (CI gate)."""
from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path

from repo_layout import REPO

PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
WF = REPO / ".github" / "workflows" / "build-bob-msi.yml"
TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"

TABLE_ROWS = (
    ("plan", "Plan", r"vendor\plan\PlanAgent.exe", "SimonBarnett/skills-visionary", "PlanAgent.exe"),
    ("priority", "Priority", r"vendor\priority\PriorityAgent.exe", "SimonBarnett/priority-mcp", "PriorityAgent.exe"),
    ("jeeves", "Jeeves", r"vendor\jeeves\JeevesAgent.exe", "SimonBarnett/jeeves-mcp", "JeevesAgent.exe"),
    ("ask", "Ask", r"vendor\ask\AskAgent.exe", "SimonBarnett/ask-mcp", "AskAgent.exe"),
    ("hours", "Hours", r"vendor\hours\HoursAgent.exe", "SimonBarnett/hours-mcp", "HoursAgent.exe"),
)


def test_fr11433_vendor_table_and_pack_gate_present():
    common = COMMON.read_text(encoding="utf-8-sig")
    pack = PACK.read_text(encoding="utf-8-sig")
    assert "Get-BobiverseBobTrayAgentsVendorTable" in common
    assert "Assert-BobiverseBobTrayAgentsVendorGate" in common
    assert "FR #11433" in common
    assert "Assert-BobiverseBobTrayAgentsVendorGate" in pack
    for row in TABLE_ROWS:
        assert row[1] in common
        assert row[2] in common
        assert row[3] in common


def test_fr11433_tray_sources_launch_vendor_exes():
    cs = TRAY.read_text(encoding="utf-8-sig")
    watch = WATCH.read_text(encoding="utf-8-sig")
    assert "void StartJeevesExe()" in cs
    assert "vendor\\jeeves\\JeevesAgent.exe" in cs or 'vendor", "jeeves", "JeevesAgent.exe"' in cs
    assert "Start-BobTrayJeevesExe" in watch
    assert r"vendor\jeeves\JeevesAgent.exe" in watch
    assert "StartWorker(\"jeeves\"" not in cs and 'StartWorker("jeeves"' not in cs


def test_fr11433_workflow_pins_test():
    wf = WF.read_text(encoding="utf-8")
    assert "test_fr11433_bob_tray_agents_vendor_gate.py" in wf
    assert "test_fr11426_bob_msi_producer_parity.py" in wf


def test_fr11433_pack_ci_refuses_ci_missing_jeeves_stub():
    pack = PACK.read_text(encoding="utf-8-sig")
    assert "ci-missing-release" not in pack
    assert "FR #11433 / #9689: jeeves-mcp release download failed" in pack


def test_fr11433_assert_fails_when_vendor_exe_missing(tmp_path: Path):
    stage = tmp_path / "bob-9.9.9"
    for sub in (
        "vendor/plan",
        "vendor/priority",
        "vendor/jeeves",
        "vendor/ask",
        "vendor/hours",
        "plan",
        "priority",
        "jeeves",
        "ask",
        "hours",
    ):
        (stage / sub).mkdir(parents=True)
    repos = {
        "plan": "SimonBarnett/skills-visionary",
        "priority": "SimonBarnett/priority-mcp",
        "jeeves": "SimonBarnett/jeeves-mcp",
        "ask": "SimonBarnett/ask-mcp",
        "hours": "SimonBarnett/hours-mcp",
    }
    for name, folder in (
        ("PlanAgent.exe", "plan"),
        ("PriorityAgent.exe", "priority"),
        ("JeevesAgent.exe", "jeeves"),
        ("AskAgent.exe", "ask"),
        ("HoursAgent.exe", "hours"),
    ):
        (stage / folder / name).write_bytes(b"MZ")
        (stage / "vendor" / folder / name).write_bytes(b"MZ")
        (stage / folder / f"{name.replace('.exe', '')}.MANIFEST.json").write_text(
            f'{{"tag":"v1.0.0-test","repo":"{repos[folder]}","asset":"{name}"}}\n',
            encoding="utf-8",
        )
    (stage / "vendor" / "jeeves" / "JeevesAgent.exe").unlink()
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
try {{
  Assert-BobiverseBobTrayAgentsVendorGate -RepoRoot '{REPO}' -Stage '{stage}' -RequireReleaseManifest | Out-Null
  throw 'expected throw'
}} catch {{
  if ($_.Exception.Message -notmatch '11433') {{ throw $_ }}
  Write-Output 'THROW_OK'
}}
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "THROW_OK" in (r.stdout or "")


def test_fr11433_assert_succeeds_when_stage_complete(tmp_path: Path):
    stage = tmp_path / "bob-9.9.9"
    for sub in (
        "vendor/plan",
        "vendor/priority",
        "vendor/jeeves",
        "vendor/ask",
        "vendor/hours",
        "plan",
        "priority",
        "jeeves",
        "ask",
        "hours",
    ):
        (stage / sub).mkdir(parents=True)
    repos = {
        "plan": "SimonBarnett/skills-visionary",
        "priority": "SimonBarnett/priority-mcp",
        "jeeves": "SimonBarnett/jeeves-mcp",
        "ask": "SimonBarnett/ask-mcp",
        "hours": "SimonBarnett/hours-mcp",
    }
    for name, folder in (
        ("PlanAgent.exe", "plan"),
        ("PriorityAgent.exe", "priority"),
        ("JeevesAgent.exe", "jeeves"),
        ("AskAgent.exe", "ask"),
        ("HoursAgent.exe", "hours"),
    ):
        (stage / folder / name).write_bytes(b"MZ")
        (stage / "vendor" / folder / name).write_bytes(b"MZ")
        (stage / folder / f"{name.replace('.exe', '')}.MANIFEST.json").write_text(
            f'{{"tag":"v1.0.0","repo":"{repos[folder]}","asset":"{name}"}}\n',
            encoding="utf-8",
        )
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$r = Assert-BobiverseBobTrayAgentsVendorGate -RepoRoot '{REPO}' -Stage '{stage}' -RequireReleaseManifest
if (-not $r.ok) {{ throw 'gate did not return ok' }}
Write-Output 'GATE_OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "GATE_OK" in (r.stdout or "")


def test_fr11467_menu_parser_skips_parent_agents_toolstrip_label():
    """FR #11467: parent miAgents line must not count as a submenu vendor label."""
    cs_stub = textwrap.dedent(
        """
        ToolStripMenuItem miAgents = new ToolStripMenuItem("Agents");
        miAgents.DropDownItems.Add(miPlan);
        ToolStripMenuItem miWorkers = new ToolStripMenuItem("Workers");
        """
    )
    ps_stub = textwrap.dedent(
        """
        $miAgents = New-Object System.Windows.Forms.ToolStripMenuItem('Agents')
        $miPlan = New-Object System.Windows.Forms.ToolStripMenuItem('Plan')
        [void]$miAgents.DropDownItems.Add($miPlan)
        $miWorkers = New-Object System.Windows.Forms.ToolStripMenuItem('Workers')
        """
    )
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$labels = @(Get-BobiverseBobTrayAgentsMenuLabelsFromSources `
  -BobTrayCsText @'
{cs_stub}'@ `
  -WatchTrayPsText @'
{ps_stub}'@)
if ($labels -contains 'Agents') {{ throw 'parent Agents label must be skipped' }}
if ($labels -notcontains 'Plan') {{ throw 'expected Plan in labels' }}
Write-Output ('OK:' + ($labels -join ','))
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "OK:Plan" in (r.stdout or "").replace(" ", "")


def test_fr11467_live_tray_sources_have_no_extra_agents_menu_label():
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$cs = [IO.File]::ReadAllText('{TRAY}')
$watch = [IO.File]::ReadAllText('{WATCH}')
$labels = @(Get-BobiverseBobTrayAgentsMenuLabelsFromSources -BobTrayCsText $cs -WatchTrayPsText $watch)
if ($labels -contains 'Agents') {{ throw 'Agents must not appear in parsed menu labels' }}
Write-Output 'LIVE_OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "LIVE_OK" in (r.stdout or "")