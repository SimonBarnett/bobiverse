"""FR #11586: route Already-merged MRB playbooks out of harvest promote patches."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

ALREADY_MERGED_MRB = (
    "**Re-offered or already-merged MRB:** ACK, then re-verify on origin/main; "
    "DONE with the same PR URL. Do not merge again."
)
AIRCS_MSI_LESSON = (
    "airc MSI INSTALLDIR follows the folder that contains the MSI (FR #10030). "
    "airc 3.0.0 install fails until service-control helpers are loaded in script scope."
)
MRB_OVERLAY_BULLET = (
    "- Already-merged MRB FIX tip: re-verify on stacked branch tip, board PASS @ fix SHA."
)
CLEAN_NEIGHBOR_BULLET = (
    "- Verify job worktree latch against origin/fr-10769 after fr-10726 merges."
)


def test_fr11586_classifier_detects_already_merged_mrb():
    assert intake.is_mrb_skill_playbook_lesson(ALREADY_MERGED_MRB)
    fix_tip = (
        "Already-merged MRB FIX tip: re-verify on stacked branch tip, board PASS."
    )
    assert intake.is_mrb_skill_playbook_lesson(fix_tip)
    assert not intake.is_mrb_skill_playbook_lesson(AIRCS_MSI_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(
        "Cloud shop seats share worker github.token; omit workflows on FR tips."
    )


def test_fr11586_mixed_airc_and_already_merged_reroutes_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = (
        "# Harvest\n\n" + intake.HARVESTED_LESSONS_HEADING + "\n\n"
        + intake.HARVEST_LESSONS_EOF_MARKER + "\n"
    )
    filer.repo_files[MRB_SKILL] = (
        "# MRB\n\n"
        + ALREADY_MERGED_MRB.split(":")[0]
        + ": existing on main.\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: airc MSI with mrb playbook",
            "body": (
                "Session summary:\nmixed\n\n"
                f"Lessons:\n- {AIRCS_MSI_LESSON}\n- {ALREADY_MERGED_MRB}\n"
            ),
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11586_mixed")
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
    assert AIRCS_MSI_LESSON in harvest_md
    assert "already-merged mrb" not in harvest_md.lower() or (
        ALREADY_MERGED_MRB.lower() not in harvest_md.lower()
    )
    assert ALREADY_MERGED_MRB in mrb_pr[0]["files"][0]["content"]


def test_fr11586_overlay_skips_inherited_mrb_neighbor(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_base = (
        "# Harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n- on main\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    filer.repo_files[HARVEST_SKILL] = main_base
    bad_neighbor = main_base.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        "<!-- harvest-tip:intake-in_ens_badmrb -->\n"
        + MRB_OVERLAY_BULLET
        + "\n<!-- harvest-tip:intake-in_ens_clean -->\n"
        + CLEAN_NEIGHBOR_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    filer.prs.append(
        {
            "repo": REPO,
            "number": 11582,
            "title": "lesson(harvest): bad bundle",
            "body": "Lessons:\n" + MRB_OVERLAY_BULLET,
            "branch": "intake/in_ens_bad",
            "files": [{"path": HARVEST_SKILL, "content": bad_neighbor}],
            "labels": ["harvest-lesson", "via-intake"],
            "draft": False,
            "url": "https://github.com/SimonBarnett/bobiverse/pull/11582",
        }
    )
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[AIRCS_MSI_LESSON],
        summary="airc only",
        filer=filer,
        intake_id="in_11586_overlay",
    )
    assert rec["state"] == "filed"
    skill_content = filer.prs[-1]["files"][0]["content"]
    assert CLEAN_NEIGHBOR_BULLET.strip() in skill_content
    assert "Already-merged MRB FIX tip" not in skill_content
    assert AIRCS_MSI_LESSON in skill_content


def test_fr11586_stale_skillfile_with_mrb_uses_main(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_base = (
        "# Harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    stale = main_base.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        "<!-- harvest-tip:intake-in_ens_stalemrb -->\n"
        + MRB_OVERLAY_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    filer.repo_files[HARVEST_SKILL] = main_base
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[AIRCS_MSI_LESSON],
        summary="stale skillfile",
        filer=filer,
        files=[{"path": HARVEST_SKILL, "content": stale}],
        intake_id="in_11586_skillfile",
    )
    assert rec["state"] == "filed"
    skill_content = filer.prs[-1]["files"][0]["content"]
    assert AIRCS_MSI_LESSON in skill_content
    assert "Already-merged MRB FIX tip" not in skill_content


def test_fr11586_mrb_only_strips_attached_harvest_skillfile(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    harvest_attach = (
        "# Harvest stale\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n- stray\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: already merged mrb only",
            "body": (
                "Session summary:\nMRB only\n\n"
                f"Lessons:\n- {ALREADY_MERGED_MRB}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
            "files": [{"path": HARVEST_SKILL, "content": harvest_attach}],
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11586_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr11586_drop_new_mrb_playbook_strips_new_tip_only():
    main_md = (
        "# Harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    head_md = main_md.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        "<!-- harvest-tip:intake-in_11586_newmrb -->\n"
        + MRB_OVERLAY_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    out = intake.drop_new_mrb_playbook_harvest_tips(main_md, head_md)
    assert "Already-merged MRB FIX tip" not in out
    assert intake.HARVEST_LESSONS_EOF_MARKER in out

    neighbor_md = main_md.replace(
        intake.HARVEST_LESSONS_EOF_MARKER,
        "<!-- harvest-tip:intake-in_11586_clean -->\n"
        + CLEAN_NEIGHBOR_BULLET
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER,
    )
    neighbor_out = intake.drop_new_mrb_playbook_harvest_tips(main_md, neighbor_md)
    assert CLEAN_NEIGHBOR_BULLET.strip() in neighbor_out