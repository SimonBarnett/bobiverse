"""FR #11074: MRB playbooks route to job-mrb; gate promote on open cited FR."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

SELF_MRB_LESSON = (
    "Self-MRB integrity moves to MRB skill + ephemeral seats; "
    "embed pin checks FR #10999 return False stub."
)

# MRB #11185 / FR #11191: harvest tips parked before intake routed them to job-mrb.
AIRCS07_MRB_LESSON = (
    "Airc CS-07 MRB: prefer service-net in Install-AircConsole; "
    "Pack Build-AircServiceNet; CI MZ check; PyInstaller home args acceptable "
    "only on airc.exe path until .NET IRC lands."
)
MRB_AIRC_VERB_LESSON = (
    "MRB airc .NET verb PRs: add shell auth-deny integration parity with STATUS "
    "and pytest pin Get-Process vs JOB GET regex before PASS"
)
AIRCS07_HYPHEN_MRB_LESSON = (
    "AIRC-CS-07 MRB: prefer airc-service-net in Install-AircConsole when staged; "
    "Pack-BobiverseRelease runs Build-AircServiceNet.ps1"
)
AIRCS07_PRODUCT_CONTROL = (
    "When staging Airc CS-07, Install-AircConsole must prefer service-net via "
    "Pack Build-AircServiceNet without expanding harvest MRB playbooks."
)


def test_fr11074_detects_mrb_skill_playbook_lesson():
    assert intake.is_mrb_skill_playbook_lesson(SELF_MRB_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(
        "Chair self-MRB removed; review_blocked_for_author is a no-op stub."
    )
    assert intake.is_mrb_skill_playbook_lesson(AIRCS07_MRB_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(MRB_AIRC_VERB_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(AIRCS07_HYPHEN_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(AIRCS07_PRODUCT_CONTROL)
    assert not intake.is_mrb_skill_playbook_lesson(
        "MSI RunInstall: Copy-BobiverseVersion must honour -MsiProductVersion"
    )


def _assert_mrb_harvest_route(tmp_path: Path, filer: intake.FakeGitHubFiler, lesson: str) -> None:
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: neutral routing probe",
            "body": f"Session summary:\nprobe\n\nLessons:\n- {lesson}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    filer.issues.append(
        {
            "repo": REPO,
            "number": 11185,
            "title": "MRB parked",
            "body": "closed",
            "labels": [],
            "state": "closed",
            "url": f"https://github.com/{REPO}/issues/11185",
        }
    )
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11191_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr11191_reroutes_aircs07_mrb_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    _assert_mrb_harvest_route(tmp_path, filer, AIRCS07_MRB_LESSON)


def test_fr11191_reroutes_mrb_airc_verb_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    _assert_mrb_harvest_route(tmp_path, filer, MRB_AIRC_VERB_LESSON)


def test_fr11191_airc_product_lesson_stays_in_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: airc install note",
            "body": (
                "Session summary:\ninstall\n\n"
                f"Lessons:\n- {AIRCS07_PRODUCT_CONTROL}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11191_control")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "harvest"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(harvest):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert HARVEST_SKILL in paths
    assert MRB_SKILL not in paths


def test_fr11074_reroutes_self_mrb_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    filer.issues.append(
        {
            "repo": REPO,
            "number": 10999,
            "title": "FR: closed implementer",
            "body": "merged",
            "labels": [],
            "state": "closed",
            "url": f"https://github.com/{REPO}/issues/10999",
        }
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: Self-MRB embed pins",
            "body": (
                "Session summary:\nFR 10999 chair gates\n\n"
                f"Lessons:\n- {SELF_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11074_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr11074_blocks_promote_while_cited_fr_open(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    filer.create_issue(
        REPO,
        "FR: example still open",
        "open implementer",
        ["feature-request"],
    )
    open_num = filer.issues[-1]["number"]
    lesson = f"Tray heal pins assert FR #{open_num} on main before harvest promote."
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: tray pin",
            "body": f"Session summary:\nwait for FR\n\nLessons:\n- {lesson}\n",
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11074_gate")
    assert rec["state"] == "harvest_promote_pending_fr"
    assert rec.get("pending_fr") == open_num
    assert filer.prs == []


def test_fr11074_ensure_helper_uses_same_gates(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    filer.create_issue(REPO, "FR open", "still open", ["feature-request"])
    open_num = filer.issues[-1]["number"]
    lesson = (
        f"Self-MRB moves to MRB skill; embed pin checks FR #{open_num} return False."
    )
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[lesson],
        summary="ensure blocked on open FR",
        filer=filer,
    )
    assert rec["state"] == "harvest_promote_pending_fr"
    assert filer.prs == []