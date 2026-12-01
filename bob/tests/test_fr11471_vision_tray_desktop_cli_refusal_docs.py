"""FR #11471: vision + skills after tray desktop-cli refusal (FR #11451); Workers menu until #11393."""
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
    assert "tray **agents** submenu (automatic" not in text.lower()
    assert "queues" in low or "queue" in low
    for name in ("Grok", "Cursor", "OpenCode"):
        assert name in s2, name


def test_vision_architecture_workers_present_refused_until_11393():
    arch = VISION.read_text(encoding="utf-8")
    arch = arch[arch.index("## Architecture") :]
    tray = arch.split("ircBob ear", 1)[0]
    assert "Workers" in tray
    assert "11393" in tray
    assert "desktop-cli" in tray.lower() or "11451" in tray
    assert "no Workers submenu" not in tray


def test_agents_md_desktop_cli_manual_not_tray_automatic_start():
    section = AGENTS.read_text(encoding="utf-8")
    section = section[section.index("## Shop worker seats") : section.index("## Hard rules")]
    low = section.lower()
    assert "11451" in section or "desktop-cli" in low
    assert "cloud" in low
    assert "11393" in section
    assert "workers** is gone" not in low
    assert "workers** removed" not in low


def test_worker_skill_no_tray_or_ear_desktop_autostart_claim():
    text = SKILL.read_text(encoding="utf-8")
    desc = text.split("description:", 1)[1].split("---", 1)[0].lower()
    assert "tray" not in desc or "refus" in desc
    start = text.index("## Start it")
    which = text.index("## Which agent starts")
    chunk = text[start:which].lower()
    assert "desktop-cli" in chunk or "11451" in chunk
    assert "workers** is gone" not in chunk
    assert "launches `bob-worker.exe --mode agent` in the interactive session" not in chunk
    assert "bob-ear.md" in text or "cloud" in chunk


def test_bob_skill_row_tray_workers_refusal_not_removed():
    row = SKILL_BOB.read_text(encoding="utf-8").split("| Agents / CLI seats |", 1)[1].split("\n|", 1)[0]
    low = row.lower()
    assert "11393" in row
    assert "11451" in row or "desktop-cli" in low
    assert "workers** removed" not in low
    assert "bobiverse-bob-worker" in row


def test_tray_dialogs_workers_menu_refusal_cite_11393():
    docs = TRAY_DOCS.read_text(encoding="utf-8")
    menu_line = next((ln for ln in docs.splitlines() if ln.lstrip().startswith("* **Menu**")), "")
    assert menu_line
    assert "Workers" in menu_line or "workers" in docs.lower()
    assert "11393" in docs
    assert "11451" in docs or "desktop-cli" in docs.lower()
    assert "No top-level **Workers** submenu (FR #11364)" not in docs


def test_tray_dialogs_fr6301_agent_starts_not_claim_rows_removed():
  """FR #6301 legacy block must not contradict FR #11471 Workers-until-#11393 contract."""
  docs = TRAY_DOCS.read_text(encoding="utf-8")
  agent_starts = docs.split("**Agent starts (FR #11364", 1)[1].split("**Labelled OpenCode keys", 1)[0]
  low = agent_starts.lower()
  assert "tray cli worker rows are removed" not in low
  assert "11393" in agent_starts
  assert "11451" in agent_starts or "desktop-cli" in low