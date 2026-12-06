"""FR #13565: job-mrb harvest tips append under ## Harvested lessons (no eof marker)."""
from pathlib import Path

import intake

JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

LESSON = (
    "FR13565 pin: apply_lessons_to_skill_md appends bobiverse-bob-job-mrb tips "
    "at plain ## Harvested lessons EOF without harvest-lessons-eof marker"
)
TIP = "<!-- harvest-tip:intake-fr13565-test -->"
HYGIENE = "## Skill / markdown diff hygiene"


def test_fr13565_job_mrb_lesson_appends_in_harvested_section_not_before_hygiene():
    base = JOB_MRB.read_text(encoding="utf-8")
    out = intake.apply_lessons_to_skill_md(
        base,
        [LESSON],
        tip_anchor="intake-fr13565-test",
        skill_book=intake.JOB_MRB_SKILL_BOOK,
    )
    assert out.count(TIP) == 1
    base_eof = base.count(intake.HARVEST_LESSONS_EOF_MARKER)
    assert out.count(intake.HARVEST_LESSONS_EOF_MARKER) == base_eof
    tip_idx = out.index(TIP)
    harvested = out.rindex("\n## Harvested lessons\n")
    hygiene_idx = out.index(HYGIENE)
    assert tip_idx > harvested
    assert tip_idx > hygiene_idx
    assert LESSON in out[tip_idx : tip_idx + 400]


def test_fr13565_intake_heading_still_uses_eof_marker():
    base = "# Book\n\n## Harvested lessons (intake)\n\n- old\n\n## Other\n\nTail.\n"
    out = intake.apply_lessons_to_skill_md(base, ["new lesson"])
    assert out.index("- new lesson") < out.index("## Other")
    assert intake.HARVEST_LESSONS_EOF_MARKER in out