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
