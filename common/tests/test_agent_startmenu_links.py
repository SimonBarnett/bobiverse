"""CI: every systray Agents item is also a Bobiverse Start Menu shortcut."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAY = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"


def agent_menu_labels() -> list[str]:
    text = TRAY.read_text(encoding="utf-8")
    start = text.find("$miAgents = New-Object System.Windows.Forms.ToolStripMenuItem('Agents')")
    end = text.find("$miWorkers = New-Object", start)
    if end < 0:
        end = text.find("$miExitMenu = New-Object", start)
    assert start >= 0 and end > start, "Agents menu block missing"
    block = text[start:end]
    labels = []
    for var in re.findall(r"\$miAgents\.DropDownItems\.Add\(\$(\w+)\)", block):
        m = re.search(
            rf"\${var} = New-Object System\.Windows\.Forms\.ToolStripMenuItem\('([^']+)'\)",
            block,
        )
        assert m, f"Agents item ${var} has no label"
        labels.append(m.group(1))
    assert labels, "Agents submenu has no links"
    return labels


def test_agents_menu_has_plan_priority_jeeves_ask_hours():
    assert agent_menu_labels() == ["Plan", "Priority", "Jeeves", "Ask", "Hours"]


def test_each_agents_link_is_a_start_menu_shortcut():
    spec = COMMON.read_text(encoding="utf-8")
    for label in agent_menu_labels():
        assert f"Add-Spec '{label}'" in spec, (
            f"systray Agents item {label!r} has no Bobiverse Start Menu shortcut"
        )


def _add_spec_line(spec: str, label: str) -> str:
    for line in spec.splitlines():
        if f"Add-Spec '{label}'" in line:
            return line
    return ""


def test_jeeves_startmenu_uses_vendor_jeeves_agent_exe():
    """FR #11433: tray Agents > Jeeves matches vendor\\jeeves\\JeevesAgent.exe."""
    text = COMMON.read_text(encoding="utf-8")
    line = _add_spec_line(text, "Jeeves")
    assert line, "Jeeves Add-Spec missing"
    assert "$jeevesExe" in line
    assert "JeevesAgent.exe" in line
    assert r"vendor\jeeves\JeevesAgent.exe" in text
    assert "bob-worker" not in line


def test_plan_priority_startmenu_stages_vendor_exe_vars():
    """Plan/Priority shortcuts use vendor\\ PlanAgent/PriorityAgent paths (FR #9640)."""
    block = COMMON.read_text(encoding="utf-8")
    anchor = block.find("# CI: common/tests/test_agent_startmenu_links.py")
    assert anchor >= 0, "Agents Start Menu block missing"
    chunk = block[anchor : anchor + 2200]
    assert r"vendor\plan\PlanAgent.exe" in chunk
    assert "Resolve-BobiverseShortcutPriorityAgentExe" in chunk
    assert "$planExe" in _add_spec_line(chunk, "Plan")
    pri_line = _add_spec_line(chunk, "Priority")
    assert "$priExe" in pri_line
    assert "Resolve-BobiverseShortcutPriorityAgentExe" in chunk
    # Priority must use embedded exe icon, never the bob systray ico default.
    assert "$priIcoLoc" in pri_line
    assert "bob-systray" not in pri_line
    assert "$priIcoLoc" in chunk and "PriorityAgent.exe" in chunk
