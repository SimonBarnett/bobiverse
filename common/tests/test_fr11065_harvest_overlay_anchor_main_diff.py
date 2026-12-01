"""FR #11065: overlay_open must skip harvest-tip anchors already on origin/main."""
from __future__ import annotations

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
TIPS_ON_MAIN = (
    "<!-- harvest-tip:intake-in_main_aa -->",
    "<!-- harvest-tip:intake-in_main_bb -->",
    "<!-- harvest-tip:intake-in_main_cc -->",
)
BULLETS_ON_MAIN = (
    "- Lesson alpha already merged on main.",
    "- Lesson beta already merged on main.",
    "- Lesson gamma already merged on main.",
)
TIPS_OPEN_ONLY = (
    "<!-- harvest-tip:intake-in_open_dd -->",
    "<!-- harvest-tip:intake-in_open_ee -->",
)
BULLETS_OPEN_ONLY = (
    "- Lesson delta only on open harvest tip.",
    "- Lesson epsilon only on open harvest tip.",
)


def _main_skill_md() -> str:
    blocks = []
    for tip, bullet in zip(TIPS_ON_MAIN, BULLETS_ON_MAIN):
        blocks.append(tip + "\n" + bullet)
    body = "\n".join(blocks) + "\n"
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + body
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def _fat_open_pr_skill_md() -> str:
    main = _main_skill_md()
    extra = []
    for tip, bullet in zip(TIPS_ON_MAIN + TIPS_OPEN_ONLY, BULLETS_ON_MAIN + BULLETS_OPEN_ONLY):
        extra.append(tip + "\n" + bullet)
    insert = "\n".join(extra) + "\n"
    return main.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        insert + intake.HARVEST_LESSONS_EOF_MARKER,
    )


def _lagging_seat_skill_file() -> str:
    """Seat SkillFile copy with heading only -- no main harvest-tip anchors yet."""
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + "- Stale seat-local stub not yet merged from default branch.\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def test_fr11065_merge_missing_skips_main_anchors_when_base_lags():
    main = _main_skill_md()
    base = _lagging_seat_skill_file()
    overlay = _fat_open_pr_skill_md()
    without_main = intake.merge_missing_harvest_tip_blocks(base, overlay)
    assert TIPS_ON_MAIN[0] in without_main
    merged = intake.merge_missing_harvest_tip_blocks(base, overlay, main_md=main)
    for tip in TIPS_ON_MAIN:
        assert tip not in merged
    for tip in TIPS_OPEN_ONLY:
        assert tip in merged
    assert merged.count(BULLETS_ON_MAIN[0].strip()) == 0


def test_fr11065_overlay_open_keeps_only_novel_anchors():
    filer = intake.FakeGitHubFiler()
    main = _main_skill_md()
    base = _lagging_seat_skill_file()
    filer.repo_files[HARVEST_SKILL] = main
    filer.prs.append(
        {
            "repo": REPO,
            "number": 11043,
            "title": "lesson(harvest): stale five-tip bundle",
            "body": "Lessons:\n" + BULLETS_OPEN_ONLY[0][2:],
            "branch": "intake/in_stale_bundle",
            "files": [{"path": HARVEST_SKILL, "content": _fat_open_pr_skill_md()}],
            "labels": ["harvest-lesson", "via-intake"],
            "draft": False,
            "url": f"https://github.com/{REPO}/pull/11043",
        }
    )
    folded = intake.overlay_open_harvest_lesson_skill_md(
        filer, REPO, HARVEST_SKILL, base, main_md=main
    )
    for tip in TIPS_ON_MAIN:
        assert tip not in folded
    for tip in TIPS_OPEN_ONLY:
        assert tip in folded
    assert BULLETS_OPEN_ONLY[0][2:] in folded
    assert BULLETS_OPEN_ONLY[1][2:] in folded