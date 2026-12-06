# -*- coding: utf-8 -*-
"""FR #13728: harvest intake must append under real ## Harvested lessons, not prose."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import intake as intake_mod  # noqa: E402

JOB_MRB_PATH = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

JOB_MRB_SNIPPET = """\
Prose cites `## Harvested lessons (intake)` inline before any real section.

## Skill / markdown diff hygiene

Checks stay here.

## Harvested lessons
- existing lesson on main
"""

NEEDLE_NEW = "FR13728 lesson appended under real heading"
NEEDLE_SKILL = "## Skill / markdown diff hygiene"


def _harvested_heading_offset(text: str) -> int:
    return text.rindex("\n## Harvested lessons\n")


def test_fr13728_apply_lessons_ignores_inline_intake_prose():
    out = intake_mod.apply_lessons_to_skill_md(
        JOB_MRB_SNIPPET,
        [NEEDLE_NEW],
        tip_anchor="fr13728-test",
        skill_book=intake_mod.JOB_MRB_SKILL_BOOK,
    )
    assert NEEDLE_NEW in out
    harvested = _harvested_heading_offset(out)
    tip = out.index("<!-- harvest-tip:fr13728-test -->")
    hygiene = out.index(NEEDLE_SKILL)
    assert harvested < tip
    assert hygiene < harvested


def test_fr13728_infer_job_mrb_book_from_skill_path_without_skill_book():
    out = intake_mod.apply_lessons_to_skill_md(
        JOB_MRB_SNIPPET,
        [NEEDLE_NEW],
        skill_path=JOB_MRB_PATH,
    )
    harvested = _harvested_heading_offset(out)
    tip = out.index(NEEDLE_NEW)
    assert tip > harvested
    assert out.count(intake_mod.HARVEST_LESSONS_EOF_MARKER) == 0


def test_fr13728_strip_premature_eof_before_harvested_section():
    broken = (
        JOB_MRB_SNIPPET.replace(
            "## Skill / markdown diff hygiene",
            intake_mod.HARVEST_LESSONS_EOF_MARKER
            + "\n\n## Skill / markdown diff hygiene",
            1,
        )
        + "\n"
        + intake_mod.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    out = intake_mod.apply_lessons_to_skill_md(
        broken,
        [NEEDLE_NEW],
        skill_book=intake_mod.JOB_MRB_SKILL_BOOK,
    )
    assert NEEDLE_NEW in out
    hygiene = out.index(NEEDLE_SKILL)
    assert out.index(intake_mod.HARVEST_LESSONS_EOF_MARKER) > hygiene
    assert out.count(intake_mod.HARVEST_LESSONS_EOF_MARKER) == 1


def test_fr13728_merge_missing_tip_blocks_before_canonical_eof():
    base = intake_mod.apply_lessons_to_skill_md(
        JOB_MRB_SNIPPET,
        ["base only"],
        skill_book=intake_mod.JOB_MRB_SKILL_BOOK,
    )
    overlay = intake_mod.apply_lessons_to_skill_md(
        JOB_MRB_SNIPPET,
        ["overlay tip"],
        tip_anchor="overlay-anchor",
        skill_book=intake_mod.JOB_MRB_SKILL_BOOK,
    )
    merged = intake_mod.merge_missing_harvest_tip_blocks(
        base,
        overlay,
        skill_book=intake_mod.JOB_MRB_SKILL_BOOK,
        skill_path=JOB_MRB_PATH,
    )
    assert "overlay tip" in merged
    assert _harvested_heading_offset(merged) < merged.index("overlay tip")


def test_fr13728_overlay_merge_passes_skill_path_for_job_mrb():
    src = Path(intake_mod.__file__).read_text(encoding="utf-8")
    assert "skill_path=path" in src
    assert 'skill_path=str(skill_path or "")' in src