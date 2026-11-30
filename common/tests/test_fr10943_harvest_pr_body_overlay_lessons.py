"""FR #10943: harvest-lesson PR body must list every new harvest-tip anchor bullet."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
SIBLING_A_TIP = "<!-- harvest-tip:intake-in_sibling_a -->"
SIBLING_A = "- Overlay sibling lesson A about gh rate limits."
SIBLING_B_TIP = "<!-- harvest-tip:intake-in_sibling_b -->"
SIBLING_B = "- Overlay sibling lesson B about seats-off markers."
NEW_LESSON = (
    "Flamingo local ear freeze: Build-BobEar at tip when gh rate-limited; "
    "Keep seats-off markers through swap."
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


def _sibling_pr_md(tip: str, bullet: str) -> str:
    base = _main_harvest_base()
    return base.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        tip + "\n" + bullet + "\n" + intake.HARVEST_LESSONS_EOF_MARKER,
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


def test_fr10943_pr_body_lists_overlay_and_intake_lessons(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_base = _main_harvest_base()
    filer.repo_files[HARVEST_SKILL] = main_base
    filer.prs.extend(
        [
            {
                "repo": REPO,
                "number": 10930,
                "title": "lesson(harvest): sibling A",
                "body": "Lessons:\n" + SIBLING_A[2:],
                "branch": "intake/in_sibling_a",
                "files": [
                    {
                        "path": HARVEST_SKILL,
                        "content": _sibling_pr_md(SIBLING_A_TIP, SIBLING_A),
                    }
                ],
                "labels": ["harvest-lesson", "via-intake"],
                "draft": False,
                "url": f"https://github.com/{REPO}/pull/10930",
            },
            {
                "repo": REPO,
                "number": 10931,
                "title": "lesson(harvest): sibling B",
                "body": "Lessons:\n" + SIBLING_B[2:],
                "branch": "intake/in_sibling_b",
                "files": [
                    {
                        "path": HARVEST_SKILL,
                        "content": _sibling_pr_md(SIBLING_B_TIP, SIBLING_B),
                    }
                ],
                "labels": ["harvest-lesson", "via-intake"],
                "draft": False,
                "url": f"https://github.com/{REPO}/pull/10931",
            },
        ]
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: flamingo ear freeze",
            "body": (
                "Session summary:\nFR harvest receipt\n\n"
                f"Lessons:\n- {NEW_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "machine": "flamingo",
            },
        }
    )
    assert err is None, err
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_fr10943test"
    )
    assert rec["state"] == "filed"
    assert rec["lesson_count"] == 3
    pr = filer.prs[-1]
    bullets = _lesson_bullets_in_pr_body(str(pr["body"]))
    assert len(bullets) == 3
    assert any("sibling lesson A" in b for b in bullets)
    assert any("sibling lesson B" in b for b in bullets)
    assert any("Flamingo local ear freeze" in b for b in bullets)
    skill_content = next(
        f["content"] for f in pr["files"] if f["path"] == HARVEST_SKILL
    )
    assert skill_content.count("<!-- harvest-tip:") >= 3


def test_fr10943_harvest_lessons_added_by_tip_anchors_unit():
    before = _main_harvest_base()
    after = _sibling_pr_md(SIBLING_A_TIP, SIBLING_A)
    after = after.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        SIBLING_B_TIP
        + "\n"
        + SIBLING_B
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    added = intake.harvest_lessons_added_by_tip_anchors(before, after)
    assert len(added) == 2
    assert "sibling lesson A" in added[0]
    assert "sibling lesson B" in added[1]


def test_fr10943_legacy_body_uses_new_lessons_when_no_new_anchors(tmp_path: Path):
    """Without overlay siblings, empty anchor delta must keep receipt bullets in the PR body."""
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_base()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: lone lesson",
            "body": "Lessons:\n- Lone receipt lesson without overlay tips.\n",
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None, err
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr10943solo")
    assert rec["state"] == "filed"
    assert rec["lesson_count"] == 1
    bullets = _lesson_bullets_in_pr_body(str(filer.prs[-1]["body"]))
    assert bullets == ["Lone receipt lesson without overlay tips."]