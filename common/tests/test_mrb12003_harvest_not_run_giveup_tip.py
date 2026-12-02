"""MRB #12003: harvest tip in_743cc1210c6b4968 — not-run vs FR8017 cooldown."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_743cc1210c6b4968 -->"
NEEDLE = (
    "not-run is not FR8017 deterministic cooldown --- use permanent giveup_seats "
    "on unaccepted, not deterministic_nack_until."
)

RELATED_NOT_RUN = "<!-- harvest-tip:intake-in_ens_3d22726f99ad -->"


def test_mrb12003_harvest_not_run_giveup_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window


def test_mrb12003_complements_same_closed_nack_tip_not_duplicate():
    """Ear not-run NACK (#ens_3d22726f99ad) is wire behaviour; this tip is chair stamp choice."""
    text = SKILL.read_text(encoding="utf-8")
    assert RELATED_NOT_RUN in text
    assert text.index(RELATED_NOT_RUN) != text.index(ANCHOR)
    assert "deterministic_nack_until" in text[text.index(ANCHOR) : text.index(ANCHOR) + 200]