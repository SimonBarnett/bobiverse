"""FR #11471 + FR #11393: vision + skills after tray desktop-cli refusal; Workers menu removed."""
from __future__ import annotations

from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
VISION = BOB / "VISION.md"
AGENTS = BOB / "AGENTS.md"
SKILL = BOB / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
SKILL_BOB = BOB / ".grok" / "skills" / "bobiverse-bob" / "SKILL.md"
TRAY_DOCS = BOB / "docs" / "bob-tray-dialogs.md"


def test_vision_s2_tray_refuses_desktop_cli_distinguishes_cloud_and_queue():
    text = VISION.read_text(encoding="utf-8")
    s2 = text.split("| S2 |", 1)[1].split("| S3 |", 1)[0]
    low = s2.lower()
    assert "desktop-cli" in low or "11451" in s2
    assert "refus" in low
    assert "cloud" in low
    assert "11393" in s2
    assert "no workers submenu" in low
    assert "tray **agents** submenu (automatic" not in text.lower()
    assert "queues" in low or "queue" in low


def test_vision_architecture_no_workers_submenu():
    arch = VISION.read_text(encoding="utf-8")
    arch = arch[arch.index("## Architecture") :]
    tray = arch.split("ircBob ear", 1)[0]
    assert "11393" in tray
    assert "no Workers submenu" in tray or "FR #11393" in tray
    assert "Workers → Grok" not in tray


def test_agents_md_desktop_cli_manual_not_tray_workers_menu():
    section = AGENTS.read_text(encoding="utf-8")
    section = section[section.index("## Shop worker seats") : section.index("## Hard rules")]
    low = section.lower()
    assert "11451" in section or "desktop-cli" in low
    assert "cloud" in low
    assert "11393" in section
    assert "no workers submenu" in low


def test_worker_skill_no_tray_workers_submenu():
    text = SKILL.read_text(encoding="utf-8")
    chunk = text[text.index("## Start it") : text.index("## Which agent starts")]
    low = chunk.lower()
    assert "11393" in chunk
    assert "no **workers** submenu" in low or "no workers submenu" in low
    assert "launches `bob-worker.exe --mode agent` in the interactive session" not in chunk


def test_bob_skill_row_tray_no_workers_menu():
    row = SKILL_BOB.read_text(encoding="utf-8").split("| Agents / CLI seats |", 1)[1].split("\n|", 1)[0]
    low = row.lower()
    assert "11393" in row
    assert "no **workers** submenu" in low or "no workers submenu" in low


def test_tray_dialogs_menu_inventory_post_11393():
    docs = TRAY_DOCS.read_text(encoding="utf-8")
    menu_line = next((ln for ln in docs.splitlines() if ln.lstrip().startswith("* **Menu**")), "")
    assert menu_line
    assert "11393" in docs
    assert "Workers** (Grok" not in menu_line
    assert "No OpenCode keys" in docs or "removed the OpenCode keys" in docs