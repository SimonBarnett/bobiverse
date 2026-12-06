"""FR #11372: vision + AGENTS + bobiverse-bob-worker docs after PR #11364 (no tray Workers)."""
from __future__ import annotations

from pathlib import Path

BOB = Path(__file__).resolve().parents[1]
VISION = BOB / "VISION.md"
AGENTS = BOB / "AGENTS.md"
SKILL = BOB / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
SKILL_BOB = BOB / ".grok" / "skills" / "bobiverse-bob" / "SKILL.md"


def test_vision_s2_ear_starts_shop_worker_not_tray_agents_submenu():
    text = VISION.read_text(encoding="utf-8")
    s2 = text.split("| S2 |", 1)[1].split("| S3 |", 1)[0]
    assert "ircBob" in s2 or "ircbob" in s2.lower()
    assert "ear" in s2.lower()
    assert "Tray **Agents** submenu (Automatic" not in text
    for name in ("Automatic", "Grok", "Cursor", "OpenCode"):
        assert name in s2, name


def test_vision_architecture_tray_agents_product_workers_refused_desktop_cli():
    arch = VISION.read_text(encoding="utf-8")
    arch = arch[arch.index("## Architecture") :]
    assert "Agents → Plan" in arch or "Agents" in arch and "Plan" in arch
    assert "Agents → bob-worker.exe --mode agent  (submenu: Automatic" not in arch
    tray = arch.split("ircBob ear", 1)[0]
    assert "11393" in tray
    assert "no Workers submenu" in tray.lower() or "FR #11393" in tray
    ear_block = arch[arch.index("ircBob ear") : arch.index("bob-worker.exe (one window)")]
    assert "cloud" in ear_block.lower()
    assert "startworker" in ear_block.lower() or "!startworker" in ear_block


def test_agents_md_tray_agents_product_only_shop_via_ear():
    text = AGENTS.read_text(encoding="utf-8")
    section = text[text.index("## Shop worker seats") : text.index("## Hard rules")]
    assert "Plan" in section and "Priority" in section and "Jeeves" in section
    assert "ear" in section.lower()
    assert "Tray **Agents** submenu (Automatic / Grok" not in text
    assert "ircBob" in section or "ear" in section.lower()


def test_worker_skill_start_it_ear_not_tray_agents_submenu():
    text = SKILL.read_text(encoding="utf-8")
    assert "tray **Agents** submenu** (Automatic / Grok" not in text
    assert "Agents submenu (Automatic / Grok" not in text.split("description:", 1)[0]
    start = text.index("## Start it")
    which = text.index("## Which agent starts")
    chunk = text[start:which]
    assert "ircBob" in chunk
    assert "command line" in chunk.lower()
    assert "Agents > Plan" in chunk or "Plan / Priority" in chunk
    for name in ("Automatic", "Grok", "Cursor", "OpenCode"):
        assert name in text, name


def test_bob_skill_tray_agents_row_ear_owned_not_tray_cli():
    text = SKILL_BOB.read_text(encoding="utf-8")
    row = text.split("| Agents / CLI seats |", 1)[1].split("\n|", 1)[0]
    low = row.lower()
    assert "plan" in low and "priority" in low
    assert "automatic, grok, cursor" not in low
    assert "ear" in low or "cloud" in low
    assert "11393" in low
    assert "no workers submenu" in low or "no **workers** submenu" in low