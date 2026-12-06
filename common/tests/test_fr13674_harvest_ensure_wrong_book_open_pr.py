"""FR #13674: Ensure must not cite an open lesson PR for a different skill book.

Live: bobiverse-jeeves-monitor harvest printed PR #13576 (bobiverse-bob-commands /
ear MEF Syntax) instead of opening a monitor-book tip.
"""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
MONITOR_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-monitor/SKILL.md"
COMMANDS_LESSON = (
    "Bob ear MEF Syntax: the cloud digest weekly path must not treat a missing "
    "MEF export as a silent pass when Syntax recovery is required."
)
MONITOR_LESSON = (
    "JeevesAgent models-webhook: monitor seats reconcile models-webhook lag against "
    "digest lastSeen before filing empty-queue gaps."
)
PR_13576 = {
    "repo": REPO,
    "number": 13576,
    "title": "lesson(bobiverse-bob-commands): Bob ear MEF Syntax cloud digest weekly...",
    "body": f"Lessons:\n- {COMMANDS_LESSON}\n",
    "labels": ["via-intake", "harvest-lesson"],
    "url": f"https://github.com/{REPO}/pull/13576",
    "draft": False,
}


def test_fr13674_wrong_book_open_pr_is_not_lesson_twin():
    filer = intake.FakeGitHubFiler()
    filer.prs.append(dict(PR_13576))
    hit = intake.find_open_harvest_lesson_twin(
        filer,
        REPO,
        [MONITOR_LESSON],
        book="bobiverse-jeeves-monitor",
        new_title="harvest: models-webhook lag",
    )
    assert hit is None


def test_fr13674_same_book_still_twins():
    filer = intake.FakeGitHubFiler()
    open_tip = dict(PR_13576)
    open_tip["title"] = f"lesson(bobiverse-jeeves-monitor): {MONITOR_LESSON[:56]}..."
    open_tip["body"] = f"Lessons:\n- {MONITOR_LESSON}\n"
    open_tip["number"] = 13600
    open_tip["url"] = f"https://github.com/{REPO}/pull/13600"
    filer.prs.append(open_tip)
    hit = intake.find_open_harvest_lesson_twin(
        filer, REPO, [MONITOR_LESSON], book="bobiverse-jeeves-monitor"
    )
    assert hit is not None
    assert hit["number"] == 13600


def test_fr13674_ensure_opens_monitor_pr_not_commands_tip(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[MONITOR_SKILL] = "# Monitor\n\n## Harvested lessons (intake)\n"
    filer.prs.append(dict(PR_13576))
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-jeeves-monitor",
        skill_path=MONITOR_SKILL,
        lessons=[MONITOR_LESSON],
        summary="models-webhook lag vs digest",
        filer=filer,
        intake_id="in_fr13674",
    )
    assert rec["state"] == "filed"
    assert rec.get("url") != PR_13576["url"]
    assert rec.get("number") != 13576


def test_fr13674_recent_twin_wrong_book_skipped():
    filer = intake.FakeGitHubFiler()
    recent = dict(PR_13576)
    recent["createdAt"] = "2026-12-06T12:00:00Z"
    filer.prs.append(recent)
    hit = intake.find_recent_harvest_lesson_twin(
        filer,
        REPO,
        [MONITOR_LESSON],
        book="bobiverse-jeeves-monitor",
        hours=24.0,
    )
    assert hit is None


def test_fr13674_overlay_skips_wrong_book_open_tip():
    filer = intake.FakeGitHubFiler()
    main = "# Monitor\n"
    filer.repo_files[MONITOR_SKILL] = main
    wrong_book_pr = dict(PR_13576)
    wrong_book_pr["files"] = [
        {"path": MONITOR_SKILL, "content": "# Monitor\n\n<!-- harvest-tip:in_wrong_book -->\n"}
    ]
    filer.prs.append(wrong_book_pr)
    merged = intake.overlay_open_harvest_lesson_skill_md(
        filer, REPO, MONITOR_SKILL, main, main_md=main
    )
    assert merged == main
    assert "in_wrong_book" not in merged


def test_fr13674_harvest_script_pins_book_gate():
    from repo_layout import ROOT

    text = (ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1").read_text(encoding="utf-8")
    assert "Test-HarvestLessonPrBookMatches" in text
    assert "FR #13674" in text or "-BookName $bookName" in text