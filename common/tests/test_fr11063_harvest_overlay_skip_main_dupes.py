"""FR #11063: overlay must not re-bundle harvest-tip bullets already on main."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MAIN_BULLET = (
    "- non_chair_overlay require_missing_queue=False plus "
    "_missing_digest_overlay_blocked narrows false digest EXIT1 on overlay hosts"
)
SIBLING_TIP = "<!-- harvest-tip:intake-in_1ccc94bf -->"
NEW_LESSON = "Novel overlay intake lesson unique to fr11063 receipt."


def _main_with_bullet() -> str:
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + MAIN_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def _sibling_dup_tip_md() -> str:
    base = _main_with_bullet()
    return base.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        SIBLING_TIP + "\n" + MAIN_BULLET + "\n" + intake.HARVEST_LESSONS_EOF_MARKER,
    )


def _lesson_bullets_in_pr_body(body: str) -> list[str]:
    lines = body.splitlines()
    out: list[str] = []
    in_block = False
    for line in lines:
        if line.strip() == "Lessons:":
            in_block = True
            continue
        if in_block:
            if line.strip().startswith("- "):
                out.append(line.strip()[2:].strip())
            elif line.strip() == "---":
                break
    return out


def test_fr11063_merge_skips_tip_when_bullet_on_main():
    main = _main_with_bullet()
    sibling = _sibling_dup_tip_md()
    merged = intake.merge_missing_harvest_tip_blocks(main, sibling)
    assert SIBLING_TIP not in merged
    assert merged.count(MAIN_BULLET.strip()) == 1


def test_fr11063_pr_body_omits_main_duplicate_overlay_tips(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main = _main_with_bullet()
    filer.repo_files[HARVEST_SKILL] = main
    filer.prs.append(
        {
            "repo": REPO,
            "number": 11041,
            "title": "lesson(harvest): walrus overlay dup",
            "body": "Lessons:\n" + MAIN_BULLET[2:],
            "branch": "intake/in_1ccc94bf",
            "files": [{"path": HARVEST_SKILL, "content": _sibling_dup_tip_md()}],
            "labels": ["harvest-lesson", "via-intake"],
            "draft": False,
            "url": f"https://github.com/{REPO}/pull/11041",
        }
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: skip overlay dupes on main",
            "body": f"Lessons:\n- {NEW_LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "machine": "redqueen",
            },
        }
    )
    assert err is None, err
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_fr11063test"
    )
    assert rec["state"] == "filed"
    assert rec["lesson_count"] == 1
    pr = filer.prs[-1]
    bullets = _lesson_bullets_in_pr_body(str(pr["body"]))
    assert bullets == [NEW_LESSON]
    skill_content = next(
        f["content"] for f in pr["files"] if f["path"] == HARVEST_SKILL
    )
    assert SIBLING_TIP not in skill_content
    assert skill_content.count(MAIN_BULLET.strip()) == 1