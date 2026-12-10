"""FR #14286: MRB pin-before-PASS / test_fr* playbooks route off harvest SKILL."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import REPO as REPO_ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

MODELS_MCP_MRB_LESSON = (
    "Models MCP FR (MRB #14284 / FR #14274): pin PUT/GET round-trip and unknown "
    "mcp id rejection in `test_fr14274_models_mcp_catalog` before PASS. "
    "Do not park under common/.grok/skills/harvest."
)
PYTEST_PIN_LESSON = (
    "Add shell auth-deny integration parity and pytest pin Get-Process vs "
    "JOB GET regex before PASS on airc verb PRs."
)
PRODUCT_LESSON = (
    "When staging Airc CS-07, Install-AircConsole must prefer service-net via "
    "Pack Build-AircServiceNet without expanding harvest MRB playbooks."
)
MRB_PASS_SUMMARY = (
    "MRB #14042 PASS FR #14040 airc MSI FindAircInstallDir gated on "
    "NOT WIX_UPGRADE_DETECTED; 9 pytest; merge gate exit 0"
)


def test_fr14286_classifier_detects_models_mcp_pin_before_pass():
    assert intake.is_mrb_skill_playbook_lesson(MODELS_MCP_MRB_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(PYTEST_PIN_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(MRB_PASS_SUMMARY)


def test_fr14286_partition_mixed_models_mcp_bundle():
    keep, mrb, fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, MODELS_MCP_MRB_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [MODELS_MCP_MRB_LESSON]
    assert fr == []


def test_fr14286_ensure_reroutes_models_mcp_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[MODELS_MCP_MRB_LESSON],
        summary="models mcp mrb pin",
        filer=filer,
        intake_id="in_14286_ensure",
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14286_skips_when_test_fr_on_main_and_job_mrb_has_playbook(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n"
    filer.repo_files[MRB_SKILL] = (
        (REPO_ROOT / MRB_SKILL).read_text(encoding="utf-8-sig")
    )
    filer.repo_files["common/tests/test_fr14274_models_mcp_catalog.py"] = (
        (
            REPO_ROOT / "common/tests/test_fr14274_models_mcp_catalog.py"
        ).read_text(encoding="utf-8-sig")
    )
    filer.issues.append(
        {
            "repo": REPO,
            "number": 14274,
            "title": "FR 14274",
            "body": "",
            "labels": [],
            "state": "closed",
            "url": f"https://github.com/{REPO}/issues/14274",
        }
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: models mcp pin replay",
            "body": (
                "Session summary:\nreplay\n\n"
                f"Lessons:\n- {MODELS_MCP_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14286_skip")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("mrb_pin_test_on_main") is True
    assert not filer.prs