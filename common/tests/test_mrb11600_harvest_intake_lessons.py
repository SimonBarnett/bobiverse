"""MRB #11600: tray FR7147 + already-merged MRB FIX intake lessons before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TRAY_ANCHOR = "<!-- harvest-tip:intake-in_ens_5afb3e19043c -->"
TRAY_NEEDLE = (
    "Tray seat paint PRs must run bob/tests/test_fr7147_tray_start_model.py before merge; "
    "Status WorkerLine must mirror Hover job-ref resolvers."
)
FIX_ANCHOR = "<!-- harvest-tip:intake-in_ens_417429a5d2c1 -->"
FIX_NEEDLE = (
    "Already-merged MRB FIX tip: re-verify on stacked branch tip, board PASS @ fix SHA, "
    "DONE without merge gate; parent product PR still needs its own MRB."
)


def test_mrb11600_harvest_intake_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor in (TRAY_ANCHOR, FIX_ANCHOR):
        assert text.count(anchor) == 1
        assert text.index(anchor) < eof
    assert TRAY_NEEDLE in text
    assert FIX_NEEDLE in text
    tray_start = text.index(TRAY_ANCHOR)
    fix_start = text.index(FIX_ANCHOR)
    assert tray_start < fix_start < eof