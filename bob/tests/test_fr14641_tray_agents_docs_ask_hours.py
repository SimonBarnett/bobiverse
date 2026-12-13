"""FR #14641: AGENTS.md + bobiverse-bob skill list Ask/Hours tray Agents (FR #14538 / #14415)."""
from __future__ import annotations

import re
from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
AGENTS = BOB / "AGENTS.md"
SKILL = BOB / ".grok" / "skills" / "bobiverse-bob" / "SKILL.md"
TRAY = BOB / "tray" / "tools" / "Watch-BobTray.ps1"

EXPECTED_MENU = ["Plan", "Priority", "Jeeves", "Ask", "Hours"]


def _tray_agent_labels() -> list[str]:
    text = TRAY.read_text(encoding="utf-8")
    start = text.find("$miAgents = New-Object System.Windows.Forms.ToolStripMenuItem('Agents')")
    end = text.find("$miWorkers = New-Object", start)
    if end < 0:
        end = text.find("$miExitMenu = New-Object", start)
    block = text[start:end]
    labels = []
    for var in re.findall(r"\$miAgents\.DropDownItems\.Add\(\$(\w+)\)", block):
        m = re.search(
            rf"\${var} = New-Object System\.Windows\.Forms\.ToolStripMenuItem\('([^']+)'\)",
            block,
        )
        assert m, f"Agents item ${var} has no label"
        labels.append(m.group(1))
    return labels


def test_agents_md_tray_agents_lists_ask_and_hours():
    section = AGENTS.read_text(encoding="utf-8")
    section = section[section.index("## Shop worker seats") : section.index("## Hard rules")]
    tray_line = next(ln for ln in section.splitlines() if "**Tray Agents**" in ln)
    for label in EXPECTED_MENU:
        assert label in tray_line, label
    assert "Jeeves** only" not in tray_line
    assert " and **Jeeves** only" not in tray_line
    assert "11393" in section
    assert "Workers submenu" in tray_line or "No Workers" in section


def test_bob_skill_tray_agents_row_lists_ask_and_hours():
    text = SKILL.read_text(encoding="utf-8")
    row = next(ln for ln in text.splitlines() if ln.startswith("| Agents / CLI seats |"))
    low = row.lower()
    for label in ("plan", "priority", "jeeves", "ask", "hours"):
        assert label in low, label
    assert "jeeves** only" not in low
    assert "14538" in row or "askagent" in low
    assert "14415" in row or "hoursagent" in low


def test_docs_match_watch_bob_tray_agents_menu():
    assert _tray_agent_labels() == EXPECTED_MENU