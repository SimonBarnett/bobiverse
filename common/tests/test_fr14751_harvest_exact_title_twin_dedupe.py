"""FR #14751: duplicate twin harvest-lesson PRs with identical truncated titles."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"

LESSON_HOLD = (
    "Depends-on parent with label hold blocks mrb_merge even when child FR is "
    "rewrite-only; post PASS board + held comment then DONE PASS without auto-merge."
)
LESSON_OTHER = (
    "Priority DBI MRB: pin FORMLINKS.SONFORM/FATFORM and FORMJOINS.TFORM/OFORM "
    "plus FR deliverable txt before PASS."
)


def _lesson_pr_title(lesson: str) -> str:
    return intake.build_lesson_pr_title("harvest", [lesson])


def test_find_open_harvest_lesson_exact_pr_title_matches():
    title = _lesson_pr_title(LESSON_HOLD)
    filer = intake.FakeGitHubFiler()
    filer.prs.append(
        {
            "repo": REPO,
            "number": 14745,
            "title": title,
            "body": "Lessons:\n- unrelated playbook text\n",
            "labels": ["via-intake", "harvest-lesson"],
            "url": f"https://github.com/{REPO}/pull/14745",
            "branch": "intake/in_a",
            "draft": False,
        }
    )
    hit = intake.find_open_harvest_lesson_exact_pr_title(
        filer, REPO, title, book="harvest"
    )
    assert hit is not None
    assert hit["number"] == 14745

    twin = intake.find_open_harvest_lesson_twin(
        filer, REPO, [LESSON_OTHER], book="harvest"
    )
    assert twin is None

    twin_hold = intake.find_open_harvest_lesson_twin(
        filer,
        REPO,
        [LESSON_HOLD, LESSON_OTHER],
        book="harvest",
    )
    assert twin_hold is not None
    assert twin_hold["number"] == 14745


def test_exact_title_blocks_second_lesson_pr_before_create(tmp_path: Path):
    title = _lesson_pr_title(LESSON_HOLD)
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\n## Harvested lessons (intake)\n"
    filer.prs.append(
        {
            "repo": REPO,
            "number": 14745,
            "title": title,
            "body": "Lessons:\n- unrelated text not matching normalized keys\n",
            "labels": ["via-intake", "harvest-lesson"],
            "url": f"https://github.com/{REPO}/pull/14745",
            "branch": "intake/in_open",
            "draft": False,
        }
    )

    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: MRB held mrb_merge playbook",
            "body": f"Session summary:\nsecond seat\n\nLessons:\n- {LESSON_HOLD}\n",
            "idempotency_key": "hv-fr14751-b",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "machine": "flamingo",
                "seat": "flamingo-cursor2",
            },
        }
    )
    assert err is None, err
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14751b")
    assert rec["state"] == "open_lesson_twin"
    assert rec["url"] == filer.prs[0]["url"]
    assert len(filer.prs) == 1


def test_harvest_lesson_pr_titles_exact_match_helper():
    t = _lesson_pr_title(LESSON_HOLD)
    assert intake.harvest_lesson_pr_titles_exact_match(t, t.upper())
    assert not intake.harvest_lesson_pr_titles_exact_match(t, t + "x")


def test_script_documents_fr14751_exact_title_twin():
    text = (ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1").read_text(encoding="utf-8")
    assert "FR #14751" in text
    assert "Test-HarvestExactLessonPrTitleTwin" in text