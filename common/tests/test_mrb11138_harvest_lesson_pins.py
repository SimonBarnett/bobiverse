"""MRB #11138: harvest-lesson diff-vs-main shrink + FIX conflict-fold airc CI paths."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_38B0 = "<!-- harvest-tip:intake-in_38b0e2eb048947a5 -->"
NEEDLE_DIFF = (
    "After main absorbs most FR vision edits, MRB diff-vs-main shrinks; "
    "still pin any net-new LOCKED bullets the PR adds"
)
NEEDLE_AIRCI = (
    "FIX conflict-fold on open FR tip: verify merge with pin tests; add Pack and new test files "
    "to airc_ci_source_paths + build-airc.yml paths so onedir staging changes re-run build-airc."
)


def test_mrb11138_harvest_lessons_before_eof_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    harvest_body = text[:eof]
    assert NEEDLE_DIFF in harvest_body
    assert NEEDLE_AIRCI in harvest_body
    assert TIP_38B0 in harvest_body
    anchor = harvest_body.index(TIP_38B0)
    assert NEEDLE_DIFF in harvest_body[anchor - len(NEEDLE_DIFF) - 8 : anchor + len(NEEDLE_AIRCI) + 8]
    assert harvest_body.count(NEEDLE_DIFF) == 1
    assert harvest_body.count(NEEDLE_AIRCI) == 1