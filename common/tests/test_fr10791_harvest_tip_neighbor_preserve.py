"""FR #10791: harvest append must not drop open-tip harvest-tip neighbor blocks."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
NEIGHBOR_TIP = "<!-- harvest-tip:intake-in_851f9698653d49bd -->"
NEIGHBOR_BULLET = (
    "- Verify job worktree latch against origin/fr-10769 after fr-10726 merges"
)
NEW_LESSON = (
    "After cloud_seats_suppressed_detail refactors to _env_seat_target_pin, "
    "update every source-order pin in test_fr10679 and test_fr10771 together."
)


def _main_harvest_base() -> str:
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + "- lesson already on main\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def _open_neighbor_tip_md() -> str:
    base = _main_harvest_base()
    return base.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        NEIGHBOR_TIP
        + "\n"
        + NEIGHBOR_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )


def test_fr10791_merge_missing_harvest_tip_blocks_before_eof():
    main_base = _main_harvest_base()
    open_tip = _open_neighbor_tip_md()
    merged = intake.merge_missing_harvest_tip_blocks(main_base, open_tip)
    assert NEIGHBOR_TIP in merged
    assert NEIGHBOR_BULLET in merged
    assert merged.index(NEIGHBOR_TIP) < merged.index(intake.HARVEST_LESSONS_EOF_MARKER)


def test_fr10791_apply_lessons_preserves_neighbor_after_overlay(tmp_path: Path):
    """Ensure-BobiverseHarvestSkillPr path: open tip on main branch, neighbor only on sibling PR."""
    filer = intake.FakeGitHubFiler()
    main_base = _main_harvest_base()
    neighbor_md = _open_neighbor_tip_md()
    filer.repo_files[HARVEST_SKILL] = main_base
    # Simulate an open harvest-lesson PR that added the neighbor tip (not on main).
    filer.prs.append(
        {
            "repo": REPO,
            "number": 10772,
            "title": "lesson(harvest): worktree latch",
            "body": "Lessons:\n" + NEIGHBOR_BULLET,
            "branch": "intake/in_851f9698653d49bd",
            "files": [{"path": HARVEST_SKILL, "content": neighbor_md}],
            "labels": ["harvest-lesson", "via-intake"],
            "draft": False,
            "url": "https://github.com/SimonBarnett/bobiverse/pull/10772",
        }
    )
    overlay_base = intake.overlay_open_harvest_lesson_skill_md(
        filer, REPO, HARVEST_SKILL, main_base
    )
    assert NEIGHBOR_TIP in overlay_base
    new_md = intake.apply_lessons_to_skill_md(
        overlay_base,
        [NEW_LESSON],
        tip_anchor="intake-in_ens_16d8ac8fb517",
    )
    assert NEIGHBOR_TIP in new_md
    assert NEIGHBOR_BULLET in new_md
    assert NEW_LESSON in new_md


def test_fr10791_ensure_skill_pr_filing_keeps_open_neighbor_tip(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_base = _main_harvest_base()
    neighbor_md = _open_neighbor_tip_md()
    filer.repo_files[HARVEST_SKILL] = main_base
    filer.prs.append(
        {
            "repo": REPO,
            "number": 10772,
            "title": "lesson(harvest): worktree latch",
            "body": "Lessons:\n" + NEIGHBOR_BULLET,
            "branch": "intake/in_851f9698653d49bd",
            "files": [{"path": HARVEST_SKILL, "content": neighbor_md}],
            "labels": ["harvest-lesson"],
            "draft": False,
            "url": "https://github.com/SimonBarnett/bobiverse/pull/10772",
        }
    )
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[NEW_LESSON],
        summary="cloud_seats_suppressed_detail pin-order",
        filer=filer,
        intake_id="in_ens_test10791",
    )
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    skill_content = next(
        f["content"] for f in pr["files"] if f["path"] == HARVEST_SKILL
    )
    assert NEIGHBOR_TIP in skill_content
    assert NEIGHBOR_BULLET in skill_content
    assert "ens_16d8ac8fb517" in skill_content or "test10791" in skill_content
    assert NEW_LESSON in skill_content