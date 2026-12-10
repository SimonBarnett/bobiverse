"""FR #14307: route closed-intake FR and Copilot-fold MRB playbooks off harvest SKILL."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
FR_SKILL = "bob/.grok/skills/bobiverse-bob-job-fr/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

COPILOT_FOLD_MRB_LESSON = (
    "When folding Copilot-MRB/PR into Copilot, keep the submitted Copilot mcps map; "
    "do not replace it with all-false."
)
CLOSED_DUP_FR_LESSON = (
    "Closed duplicate/twin intake → NACK before gh pr create"
)
PRE_WORKTREE_FR_LESSON = (
    "FR pre-worktree OPEN: confirm assigned issue is OPEN before git worktree add; "
    "GIVEUP issue-closed-not-offerable-fr when chair offered a closed via-intake receipt."
)
PRODUCT_LESSON = (
    "When folding Copilot-MRB/PR into Copilot, tray Weights Save must not drop bob-mcp "
    "from the digest pools map without an explicit operator toggle."
)


def test_fr14307_classifier_detects_copilot_fold_and_closed_fr_lessons():
    assert intake.is_mrb_skill_playbook_lesson(COPILOT_FOLD_MRB_LESSON)
    assert intake.is_fr_process_routing_lesson(CLOSED_DUP_FR_LESSON)
    assert intake.is_fr_process_routing_lesson(PRE_WORKTREE_FR_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_fr_process_routing_lesson(PRODUCT_LESSON)


def test_fr14307_partition_mixed_copilot_and_fr():
    keep, mrb, fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, COPILOT_FOLD_MRB_LESSON, CLOSED_DUP_FR_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [COPILOT_FOLD_MRB_LESSON]
    assert fr == [CLOSED_DUP_FR_LESSON]


def test_fr14307_ensure_reroutes_copilot_fold_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[COPILOT_FOLD_MRB_LESSON],
        summary="copilot mcps fold mrb",
        filer=filer,
        intake_id="in_14307_copilot",
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14307_ensure_reroutes_closed_dup_fr_lesson_to_job_fr(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[FR_SKILL] = "# FR\n\nThin.\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[PRE_WORKTREE_FR_LESSON],
        summary="pre-worktree closed intake",
        filer=filer,
        intake_id="in_14307_fr",
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-fr"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-fr):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert FR_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14307_filter_drops_fr_and_mrb_from_harvest_append():
    out = intake.filter_harvest_wrong_book_lessons(
        intake.FakeGitHubFiler(),
        REPO,
        "harvest",
        HARVEST_SKILL,
        [PRODUCT_LESSON, COPILOT_FOLD_MRB_LESSON, CLOSED_DUP_FR_LESSON],
    )
    assert out == [PRODUCT_LESSON]


def test_fr14307_issue_closed_not_offerable_fr_routes_without_intake_fr_cue():
    """Operational FR playbook stem must route without 'intake fr' meta cue (MRB hostile)."""
    lesson = "GIVEUP issue-closed-not-offerable-fr when chair offered closed intake"
    assert intake.is_fr_process_routing_lesson(lesson)
    assert not intake.is_mrb_skill_playbook_lesson(lesson)


def test_fr14307_fr_already_covered_when_closed_dup_on_main():
    filer = intake.FakeGitHubFiler()
    filer.repo_files[FR_SKILL] = (
        "# FR\n\nClosed duplicate/twin intake; issue still open before worktree add.\n"
    )
    assert intake.fr_process_routing_already_covered(filer, REPO)