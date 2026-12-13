"""FR #14648: VISION S2 + bobiverse-bob-worker skill list Ask/Hours tray Agents."""
from __future__ import annotations

import re
from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
VISION = BOB / "VISION.md"
SKILL = BOB / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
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


def _vision_s2_cell() -> str:
    text = VISION.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("| S2 |"):
            return line
    raise AssertionError("VISION.md missing S2 row")


def test_vision_s2_lists_five_tray_agents():
    row = _vision_s2_cell()
    for label in EXPECTED_MENU:
        assert label in row, label
    assert "Jeeves only" not in row
    assert "14538" in row or "Ask" in row
    assert "14415" in row or "Hours" in row
    assert "11393" in row


def test_vision_architecture_tree_lists_ask_and_hours():
    text = VISION.read_text(encoding="utf-8")
    arch = text[text.index("## Architecture") : text.index("ircBob ear")]
    agents_line = next(ln for ln in arch.splitlines() if "Agents →" in ln)
    for label in EXPECTED_MENU:
        assert label in agents_line, label
    assert "Jeeves only" not in agents_line


def test_worker_skill_lists_ask_and_hours_not_jeeves_only():
    text = SKILL.read_text(encoding="utf-8")
    body_start = text.find("## Start it (three ways)")
    section = text[body_start : text.find("## ALWAYS a NEW agent")]
    agents_line = next(ln for ln in section.splitlines() if "**Agents**" in ln)
    for label in EXPECTED_MENU:
        assert label in agents_line, label
    assert "Jeeves only" not in agents_line
    desc_block = text.split("description:", 1)[-1].split("---", 1)[0].lower()
    for label in ("plan", "priority", "jeeves", "ask", "hours"):
        assert label in desc_block, label
    assert "jeeves;" not in desc_block.split("ask")[0] or "ask" in desc_block
    assert "14538" in text or "askagent" in desc_block
    assert "14415" in text or "hoursagent" in desc_block


def test_docs_match_watch_bob_tray_agents_menu():
    assert _tray_agent_labels() == EXPECTED_MENU