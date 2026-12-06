"""MRB #13566: FR #13565 prose (intake) citations must not steal job-mrb insert anchor."""
import intake


def test_mrb13566_job_mrb_appends_after_plain_heading_not_prose_intake_cite():
    base = (
        "# Book\n\n"
        "Docs mention ## Harvested lessons (intake) mid-sentence.\n\n"
        "## Skill / markdown diff hygiene\n\n"
        "Rules.\n\n"
        "## Harvested lessons\n\n"
        "- keep me\n"
    )
    out = intake.apply_lessons_to_skill_md(
        base,
        ["hostile mrb13566 bullet"],
        tip_anchor="mrb13566-prose",
        skill_book=intake.JOB_MRB_SKILL_BOOK,
    )
    assert "<!-- harvest-tip:mrb13566-prose -->" in out
    assert out.count(intake.HARVEST_LESSONS_EOF_MARKER) == 0
    hygiene = out.index("## Skill / markdown diff hygiene")
    tip = out.index("<!-- harvest-tip:mrb13566-prose -->")
    assert tip > hygiene
    assert out.rstrip().endswith("- hostile mrb13566 bullet")
