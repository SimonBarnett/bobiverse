"""FR #13976: fleet-ops in_d2225 lesson matches EarDial.RunForever wiring (PR #13974)."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
MARKER = "<!-- harvest-tip:intake-in_d2225c9ad6314cc2 -->"


def test_fr13976_run_forever_lesson_supersedes_no_wss_bullet():
    text = SKILL.read_text(encoding="utf-8")
    block_start = text.index(MARKER)
    eof = text.index("<!-- harvest-lessons-eof -->")
    window = text[block_start:eof]
    assert "reconnect attempt=" in window
    assert "registration-timeout" in window
    assert "socket-closed" in window
    assert "sasl-fail" in window
    assert "FR #13451" in window