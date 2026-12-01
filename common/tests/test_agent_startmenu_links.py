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


def test_agents_menu_has_plan_priority_jeeves():
    assert agent_menu_labels() == ["Plan", "Priority", "Jeeves"]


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


def test_jeeves_startmenu_uses_bob_worker_not_vendor_exe():
    """FR #9640: tray Agents > Jeeves is bob-worker --mode jeeves (not vendor JeevesAgent.exe)."""
    line = _add_spec_line(COMMON.read_text(encoding="utf-8"), "Jeeves")
    assert line, "Jeeves Add-Spec missing"
    assert "bob-worker" in line and "--mode jeeves" in line
    assert "JeevesAgent.exe" not in line


def test_plan_priority_startmenu_stages_vendor_exe_vars():
    """Plan/Priority shortcuts use vendor\\ PlanAgent/PriorityAgent paths (FR #9640)."""
    block = COMMON.read_text(encoding="utf-8")
    anchor = block.find("# CI: common/tests/test_agent_startmenu_links.py")
    assert anchor >= 0, "Agents Start Menu block missing"
    chunk = block[anchor : anchor + 1200]
    assert r"vendor\plan\PlanAgent.exe" in chunk
    assert r"vendor\priority\PriorityAgent.exe" in chunk
    assert "$planExe" in _add_spec_line(chunk, "Plan")
    assert "$priExe" in _add_spec_line(chunk, "Priority")
