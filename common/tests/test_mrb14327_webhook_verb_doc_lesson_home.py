"""MRB #14327: webhook verb-doc lesson lives in bobiverse-jeeves, not harvest SKILL."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JEEVES_SKILL = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Document every verb the handler accepts, including HEAD on safe reads and explicit 405s"
)
TIP = "in_ens_cfc6b6eed39b"


def test_mrb14327_webhook_verb_lesson_in_jeeves_skill_contiguous():
    text = JEEVES_SKILL.read_text(encoding="utf-8")
    assert NEEDLE in text
    i = text.index(NEEDLE)
    window = text[i : i + 320]
    assert "gen_bob_webhook_docs_html.py" in window
    assert TIP in window


def test_mrb14327_webhook_verb_lesson_absent_from_harvest_skill():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text