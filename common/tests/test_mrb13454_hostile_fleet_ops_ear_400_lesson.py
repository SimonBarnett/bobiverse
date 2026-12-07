"""MRB #13454: pin bob-ear 4.0.0 cutover harvest lesson in fleet-ops (intake in_d2225)."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
MARKER = "<!-- harvest-tip:intake-in_d2225c9ad6314cc2 -->"


def test_mrb13454_ear_400_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert MARKER in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    block_start = text.index(MARKER)
    assert block_start < eof
    window = text[block_start:eof]
    assert "PublishSingleFile false" in window
    assert "MarchHare unelevated Administrator" in window
    assert "EarDial.RunForever" in window
    assert "PR #13974" in window
    assert "EarWorker only waits and never opens WSS" not in window