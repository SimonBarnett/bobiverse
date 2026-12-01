"""FR #11072: stale -SkillFile base must not drop on-main harvest-tip neighbors."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MAIN_TIP = "<!-- harvest-tip:intake-in_019e46866ec7418a -->"
MAIN_BULLET = (
    "- heal_bored_latency recycle_skipped:no_machine on marchhare-cloudN: "
    "_seat_machine_id in enqueue_recycleseat_shop_only and marchhare-cloudN "
    "stall keys in _bored_latency_stable_key"
)
NEW_LESSON = (
    "Job Start and Job End stamp work_since on the digest worker row. "
    "The tray line shows that age as Nm. Do not print the word progress."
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


def _main_with_bored_latency_tip() -> str:
    return _main_harvest_base().replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        MAIN_TIP + "\n" + MAIN_BULLET + "\n" + intake.HARVEST_LESSONS_EOF_MARKER,
    )


def test_fr11072_stale_skillfile_keeps_on_main_harvest_tip(tmp_path: Path):
    """Ensure-BobiverseHarvestSkillPr: Seat SkillFile lags main; pins must survive append."""
    filer = intake.FakeGitHubFiler()
    main_md = _main_with_bored_latency_tip()
    stale_skillfile = _main_harvest_base()
    filer.repo_files[HARVEST_SKILL] = main_md
    files = [{"path": HARVEST_SKILL, "content": stale_skillfile}]
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[NEW_LESSON],
        summary="work_since tray label",
        filer=filer,
        files=files,
        intake_id="in_ens_test11072",
    )
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    skill_content = next(
        f["content"] for f in pr["files"] if f["path"] == HARVEST_SKILL
    )
    assert MAIN_TIP in skill_content
    assert MAIN_BULLET.strip() in skill_content
    assert NEW_LESSON in skill_content
    assert skill_content.count(MAIN_BULLET.strip()) == 1