"""FR #13853: Cloud MRB playbooks route to job-mrb, not lesson(harvest)."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

CLOUD_MRB_LESSON = (
    "Cloud MRB: prime_cloud_seat_config must pin BOB_JOB_WORKTREE_BASE before "
    "repo clone env; MRB fetch uses rebind_clone_after_install_fetch_failure "
    "on install FETCH_HEAD contention"
)
OFFER_GAP_LESSON = (
    "When intake files an offer-gap after merge, twin-check #13811 class "
    "PR #13816 on main before opening a second implement tip."
)
HANDED_LESSON = (
    "When Handed blocks NextFromWork after QUIT, pin HandedOwner per nick and "
    "release via DropPending/ReleaseHandedForDepartedNick skipping done keys."
)


def test_fr13853_detects_cloud_mrb_playbook_lesson():
    assert intake.is_mrb_skill_playbook_lesson(CLOUD_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(OFFER_GAP_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(HANDED_LESSON)


def test_fr13853_partition_cloud_mrb_from_mixed_bundle():
    keep, mrb, fr = intake.partition_harvest_and_mrb_lessons(
        [OFFER_GAP_LESSON, CLOUD_MRB_LESSON, HANDED_LESSON]
    )
    assert keep == [OFFER_GAP_LESSON, HANDED_LESSON]
    assert mrb == [CLOUD_MRB_LESSON]
    assert fr == []


def test_fr13853_reroutes_pure_cloud_mrb_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: cloud mrb worktree prep",
            "body": (
                "Session summary:\ncloud MRB\n\n"
                f"Lessons:\n- {CLOUD_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13853_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr13853_mixed_bundle_splits_cloud_mrb_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: offer-gap plus cloud mrb bundle",
            "body": (
                "Session summary:\nmixed MRB #13849 class\n\n"
                f"Lessons:\n- {OFFER_GAP_LESSON}\n- {CLOUD_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13853_mix")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "harvest"
    assert rec.get("mrb_reroute_url")
    harvest_pr = [
        p
        for p in filer.prs
        if HARVEST_SKILL in [f.get("path") for f in p.get("files") or []]
    ]
    mrb_pr = [
        p
        for p in filer.prs
        if MRB_SKILL in [f.get("path") for f in p.get("files") or []]
    ]
    assert len(harvest_pr) == 1
    assert len(mrb_pr) == 1
    harvest_md = harvest_pr[0]["files"][0]["content"]
    mrb_md = mrb_pr[0]["files"][0]["content"]
    assert OFFER_GAP_LESSON in harvest_md
    assert CLOUD_MRB_LESSON not in harvest_md
    assert CLOUD_MRB_LESSON in mrb_md