"""FR #14655: bob-tray-dialogs.md menu lists Ask/Hours tray Agents (FR #14538 / #14415)."""
from __future__ import annotations

import re
from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
DOCS = BOB / "docs" / "bob-tray-dialogs.md"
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


def test_tray_dialogs_menu_lists_five_agents_no_workers():
    docs = DOCS.read_text(encoding="utf-8")
    menu_line = next(
        (ln for ln in docs.splitlines() if ln.lstrip().startswith("* **Menu**")),
        "",
    )
    assert menu_line, "expected Menu inventory bullet"
    for label in EXPECTED_MENU:
        assert label in menu_line, label
    assert "Jeeves)" not in menu_line.split("Ask")[0] or "Ask" in menu_line
    assert "Workers** (Grok" not in menu_line
    assert "11393" in menu_line or "11393" in docs


def test_tray_dialogs_agents_bullet_lists_ask_and_hours():
    docs = DOCS.read_text(encoding="utf-8")
    agents_line = next(
        (
            ln
            for ln in docs.splitlines()
            if ln.lstrip().startswith("* **Agents**") and "product" in ln
        ),
        "",
    )
    assert agents_line, "expected Agents product-seat bullet"
    for label in EXPECTED_MENU:
        assert label in agents_line, label
    low = agents_line.lower()
    assert "workers" not in low or "no **workers**" in low or "no workers" in low
    assert "14538" in agents_line or "askagent" in low
    assert "14415" in agents_line or "hoursagent" in low


def test_docs_match_watch_bob_tray_agents_menu():
    assert _tray_agent_labels() == EXPECTED_MENU