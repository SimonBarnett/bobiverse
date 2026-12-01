"""FR #11015: harvest Walrus overlay tip must cite real monitor symbols."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRCBOB = ROOT / "jeeves" / "tools" / "monitor" / "ircbob_ear.py"
COMMON = ROOT / "jeeves" / "tools" / "monitor" / "_common.py"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
OVERLAY_LESSON = (
    "Walrus overlay: ircbob_ear uses _common.non_chair_overlay(require_missing_queue=False) "
    "and _missing_digest_overlay_blocked so unknown child probe does not fake ear-down"
)
OLD_OVERLAY_LESSON = (
    "Walrus overlay: non_chair_overlay(require_missing_queue=False) plus narrow "
    "_missing_digest_overlay_blocked so unknown child probe does not fake ear-down"
)


def test_fr11015_missing_digest_helper_lives_in_ircbob_ear():
    text = IRCBOB.read_text(encoding="utf-8")
    assert "def _missing_digest_overlay_blocked" in text


def test_fr11015_non_chair_overlay_in_common_only():
    common = COMMON.read_text(encoding="utf-8")
    assert "def non_chair_overlay" in common
    assert "_missing_digest_overlay_blocked" not in common


def test_fr11015_harvest_lesson_names_ircbob_ear_symbols():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert OLD_OVERLAY_LESSON not in text
    assert OVERLAY_LESSON in text
    assert text.count(OVERLAY_LESSON) == 1