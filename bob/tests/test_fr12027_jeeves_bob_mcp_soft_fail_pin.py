"""FR #12027: pin digest lesson — JeevesAgent must not FATAL when bob.ntsa.uk/mcp is down (jeeves-mcp)."""
from pathlib import Path

from repo_layout import REPO

LESSONS = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"


def test_fr12027_digest_lesson_pins_bob_mcp_host():
    text = LESSONS.read_text(encoding="utf-8")
    assert "Agents>Jeeves" in text
    assert "--root J:\\" in text or "--root J:" in text
    assert "bob-mcp.ntsa.uk" in text
    assert "bob.ntsa.uk/mcp" in text