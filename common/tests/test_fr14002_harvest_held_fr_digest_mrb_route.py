"""FR #14002: refuse held-fr-digest MRB playbooks in harvest promote (class PR #13999)."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

HELD_FR_DIGEST_MRB_LESSON = (
    "On held fr-digest children: hostile-review the tip, post PASS @ head SHA, "
    "comment held-not-merged, skip merge_gate --merge, DONE PASS."
)
PRODUCT_LESSON = (
    "Order-dependent jeeves pytest: autoseeded fleet registry invalidates redqueen "
    "seat nicks; health probes need tmp_path + mocks; stuck-sweep pause capacity "
    "must snapshot before digest bookkeeping flips doing to idle."
)
UNHELD_DIGEST_GATE = "unheld fr-digest uses ok-fr-digest (BOB-G1)"


def test_fr14002_detects_held_fr_digest_mrb_lesson():
    assert intake.is_mrb_skill_playbook_lesson(HELD_FR_DIGEST_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(UNHELD_DIGEST_GATE)


def test_fr14002_partition_held_digest_mrb_line():
    keep, mrb, fr_lines = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, HELD_FR_DIGEST_MRB_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [HELD_FR_DIGEST_MRB_LESSON]
    assert fr_lines == []


def test_fr14002_reroutes_pure_held_digest_mrb_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: held fr-digest MRB closeout",
            "body": (
                "Session summary:\nMRB on held child\n\n"
                f"Lessons:\n- {HELD_FR_DIGEST_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14002_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14002_drop_new_mrb_playbook_strips_held_digest_tip():
    main_md = (
        "# Harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    head_md = main_md.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        f"- {PRODUCT_LESSON}\n"
        "<!-- harvest-tip:in_ens_56c1270ff355 -->\n"
        + f"- {HELD_FR_DIGEST_MRB_LESSON}\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    out = intake.drop_new_mrb_playbook_harvest_tips(main_md, head_md)
    assert HELD_FR_DIGEST_MRB_LESSON not in out
    assert PRODUCT_LESSON in out
