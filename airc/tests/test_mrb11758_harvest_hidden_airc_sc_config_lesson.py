"""MRB #11758: hidden Airc sc config / MSI custom-action harvest (in_ens_9b3c8df107db)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_9b3c8df107db -->"
NEEDLE = (
    "denies sc config to the MSI custom-action token (exit 5). "
    "The SYSTEM scheduled-task sc helper also does not finish inside that custom action. "
    "Presence for install decisions is the SCM registry key, not a 90s SYSTEM query."
)


def test_mrb11758_hidden_airc_sc_config_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 420]
    assert NEEDLE in window