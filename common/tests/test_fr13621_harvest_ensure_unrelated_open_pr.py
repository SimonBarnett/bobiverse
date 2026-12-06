"""FR #13621: Ensure must not return an unrelated open harvest-lesson PR.

Live: HELO/ProductVersion lesson linked to open #13571 (grok auth-path) because
intake.py twin matching still treated two shared distinctive tokens as a cover.
"""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
BOB_SKILL = "bob/.grok/skills/bobiverse-bob/SKILL.md"

GROK_AUTH_LESSON = (
    "A net8 LocalSystem bob-ear weekly digest post must resolve grok auth the "
    "same way as python xai_weekly_auth_path: install run/grok-auth-path.txt first "
    "(skip any path containing systemprofile), then LastLoggedOnSAMUser, then "
    "Administrator, then the bob home."
)
HELO_BUILD_LESSON = (
    "HELO build reads bob-ear.exe ProductVersion so cloud seats report the MSI "
    "identity the ear actually runs."
)
PR_13571 = {
    "repo": REPO,
    "number": 13571,
    "title": (
        "lesson(bobiverse-bob): A net8 LocalSystem bob-ear weekly digest post "
        "must resolve grok auth the..."
    ),
    "body": f"Lessons:\n- {GROK_AUTH_LESSON}\n",
    "labels": ["via-intake", "harvest-lesson"],
    "url": f"https://github.com/{REPO}/pull/13571",
    "draft": False,
}


def test_fr13621_open_lesson_false_twin_blocks_grok_auth_pr():
    assert intake._harvest_open_lesson_false_twin(
        PR_13571,
        [HELO_BUILD_LESSON],
        new_title="harvest: HELO build ProductVersion",
    )


def test_fr13621_unrelated_grok_auth_pr_does_not_cover_helo_lesson():
    assert not intake.harvest_pr_covers_new_lesson(
        str(PR_13571["title"]),
        GROK_AUTH_LESSON,
        HELO_BUILD_LESSON,
        new_title="harvest: HELO build ProductVersion",
    )
    assert not intake._harvest_pr_matches_lessons(
        PR_13571,
        [HELO_BUILD_LESSON],
        new_title="harvest: HELO build ProductVersion",
    )


def test_fr13621_ensure_opens_pr_not_open_grok_auth_twin(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[BOB_SKILL] = "# Bob\n\n## Harvested lessons (intake)\n"
    filer.prs.append(dict(PR_13571))
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-bob",
        skill_path=BOB_SKILL,
        lessons=[HELO_BUILD_LESSON],
        summary="HELO build ProductVersion on cloud seats",
        filer=filer,
        intake_id="in_fr13621",
    )
    assert rec["state"] == "filed"
    assert rec.get("url") != PR_13571["url"]
    assert rec.get("number") != 13571


def test_fr6741_two_shared_tokens_still_not_overlap():
    assert not intake._harvest_lesson_distinctive_overlap(
        "fixture probes vendor secrets entry box",
        "how-to-plan plan-folder fetch cwd shape locked",
    )


def test_fr6741_five_shared_tokens_are_overlap():
    blob = "alpha bravo charlie delta echo extra"
    lesson = "alpha bravo charlie delta echo foxtrot"
    assert intake._harvest_lesson_distinctive_overlap(blob, lesson)