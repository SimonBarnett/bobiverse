"""FR #11376: bobiverse-bob skill + bob-tray-dialogs after FR #11364 (no tray Workers)."""
from __future__ import annotations

from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
SKILL = BOB / ".grok" / "skills" / "bobiverse-bob" / "SKILL.md"
DOCS = BOB / "docs" / "bob-tray-dialogs.md"


def test_bob_skill_agents_plan_not_tray_cli_submenu():
    text = SKILL.read_text(encoding="utf-8")
    row = next(ln for ln in text.splitlines() if ln.startswith("| Agents / CLI seats |"))
    assert "Tray **Agents** lists Automatic" not in row
    assert "Plan" in row and "Priority" in row and "Jeeves" in row
    assert "11364" in row or "ircBob" in row
    assert "bobiverse-bob-worker" in row


def test_tray_dialogs_menu_inventory_workers_refusal_11393():
    docs = DOCS.read_text(encoding="utf-8")
    menu_line = next(
        (ln for ln in docs.splitlines() if ln.lstrip().startswith("* **Menu**")),
        "",
    )
    assert menu_line, "expected Menu inventory bullet"
    assert "Workers" in menu_line or "workers" in docs.lower()
    assert "Plan, Priority, Jeeves" in menu_line
    assert "11393" in docs
    assert "11451" in docs or "desktop-cli" in docs.lower()
    assert "No top-level **Workers** submenu (FR #11364)" not in docs


def test_tray_dialogs_no_list_agents_submenu_prose():
    docs = DOCS.read_text(encoding="utf-8")
    assert "Opening the Workers submenu asks `bob-worker.exe --list-agents`" not in docs