"""MRB #11731: hidden Airc removal harvest tip (intake in_ens_e54efc5402d2)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_e54efc5402d2 -->"
NEEDLE = "clear failure-restart actions and confirm the airc-service-net process is gone before sc delete"


def test_mrb11731_hidden_airc_remove_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 420]
    assert NEEDLE in window
    assert "Wait-BobiverseServiceGone" in window
    assert "1603" in window