"""FR #14501: held fr-digest MRB lesson PRs dedupe on-main harvest-tip / bullets."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
MRB_SKILL = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]
TIP_HOLD = "intake-in_ens_975c99362fb9"
TIP_DIGEST = "intake-in_ens_48939e0505d7"

# MRB #14500 paraphrase of bullets already on main under TIP_HOLD / TIP_DIGEST.
PARAPHRASE_HOLD = (
    "fr-digest parent still labeled hold => MRB PASS board + held comment, "
    "no mrb_merge_gate merge"
)
NOVEL_LESSON = (
    "FR-14501-only: unique cloud seat pytest pin for mrb merge gate window xyzzy"
)


def _main_job_mrb_with_digest_hold_tips() -> str:
    return (
        "# bobiverse bob - MRB job (hostile review)\n\n"
        "## Harvested lessons\n"
        f"<!-- harvest-tip:{TIP_DIGEST} -->\n"
        "- **MRB digest with hold label (MRB #13742):** when a child MRB sits under "
        "a held `fr-digest` parent, post the PASS board and send `DONE MRB ... PASS` "
        "but do **not** run `mrb_merge_gate --merge` until unhold.\n"
        f"<!-- harvest-tip:{TIP_HOLD} -->\n"
        "- fr-digest hold: MRB PASS @ head SHA, mrb_merge_gate exit 2 on linked hold "
        "label, DONE PASS without auto-merge until digest unhold.\n"
    )


def test_mrb_fr_digest_hold_incident_class_matches_paraphrase():
    assert intake._mrb_fr_digest_hold_incident_class(PARAPHRASE_HOLD)
    on_main = (
        "fr-digest hold: MRB PASS @ head SHA, mrb_merge_gate exit 2 on linked hold "
        "label, DONE PASS without auto-merge until digest unhold."
    )
    assert (
        intake._mrb_fr_digest_hold_incident_class(on_main)
        == intake._mrb_fr_digest_hold_incident_class(PARAPHRASE_HOLD)
    )


def test_ensure_skill_pr_skips_duplicate_fr_digest_hold_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[MRB_SKILL] = _main_job_mrb_with_digest_hold_tips()
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-bob-job-mrb",
        skill_path=MRB_SKILL,
        lessons=[PARAPHRASE_HOLD],
        summary="MRB #14497 PASS held digest",
        seat="flamingo-cursor1",
        filer=filer,
        intake_id="in_ens_09324e49f6e2",
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("lesson_count", 1) == 0
    markers = rec.get("covered_tip_markers") or []
    assert TIP_HOLD in markers or TIP_DIGEST in markers
    assert filer.prs == []


def test_ensure_skill_pr_opens_pr_for_novel_mrb_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[MRB_SKILL] = _main_job_mrb_with_digest_hold_tips()
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-bob-job-mrb",
        skill_path=MRB_SKILL,
        lessons=[NOVEL_LESSON],
        summary="novel mrb lesson",
        filer=filer,
        intake_id="in_fr14501novel",
    )
    assert rec["state"] == "filed"
    assert len(filer.prs) == 1
    assert NOVEL_LESSON in str(filer.prs[0].get("body") or "")