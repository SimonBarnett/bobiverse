"""MRB #11737: pin harvest lesson intake in_ens_64a0106f29cf (FR #11730 follow-on)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WT_SKILL = Path(os.environ.get("BOB_MRB11737_SKILL", ""))
SKILL = (
    WT_SKILL
    if WT_SKILL.is_file()
    else ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_ens_64a0106f29cf -->"
NEEDLE = (
    "When hidden own-process services have failure-restart actions, clear actions before sc stop"
    " and fail the gone-wait if queryex shows RUNNING during sc delete."
)


def test_mrb11737_harvest_sc_failure_restart_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window