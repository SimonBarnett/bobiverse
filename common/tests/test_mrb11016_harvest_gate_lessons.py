"""MRB #11016: pin bundled harvest gate lessons (duplicate overlay tip dropped)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_ens_6068d040da4c -->",
        "Check row_require_machine before bobiverse machine GIVEUP; body require_machine: alone does not pin",
    ),
    (
        "<!-- harvest-tip:intake-in_f7ee15af68c6493d -->",
        "unheld fr-digest uses ok-fr-digest (BOB-G1)",
    ),
    (
        "<!-- harvest-tip:intake-in_0b79506d920a4733 -->",
        "reuse coerced capture blobs (outStr) for -match gates",
    ),
    (
        "<!-- harvest-tip:intake-in_584312a6c5584837 -->",
        "run_dir/cursor-home USERPROFILE (seed cli-config once) like GROK_HOME",
    ),
    (
        "<!-- harvest-tip:intake-in_0884ff42cb674eef -->",
        "Docs-only gate-decision PRs: re-run fr9858/fr9434/fr10059",
    ),
)


def test_mrb11016_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, needle in LESSONS:
        assert tip in text
        pos = text.index(tip)
        assert pos < eof
        window = text[pos : pos + 400]
        assert needle in window


def test_mrb11016_no_duplicate_overlay_intake_anchor():
    text = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_e97550ec5ab54cb2" not in text