"""FR #13971: install-recover harvest lessons route to bobiverse-fleet-ops."""

from __future__ import annotations

import subprocess
from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
FLEET_SKILL = intake.SKILL_BOOK_PATHS["bobiverse-fleet-ops"]
HARVEST_PS1 = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"

LESSON = (
    "When heal reports service absent and no updater backup, pass StateDir into "
    "Restore-BobiverseServiceAfterFailedInstall and reregister from InstallRoot "
    "before intake."
)

MSI_RECOVER_LESSON = (
    "After UI MSI recover left ircBob Stopped, run Recover-BobiverseService before filing."
)


def test_fr13971_is_fleet_ops_install_recover_detector():
    assert intake.is_fleet_ops_install_recover_harvest_lesson(LESSON)
    assert intake.is_fleet_ops_install_recover_harvest_lesson(MSI_RECOVER_LESSON)
    assert intake.is_fleet_ops_install_recover_harvest_lesson(
        "Update-BobiverseService Apply must pass -StateDir into heal paths."
    )
    assert not intake.is_fleet_ops_install_recover_harvest_lesson(
        "generic harvest honesty-box process tip"
    )


def test_fr13971_resolve_harvest_default_yields_fleet_ops():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: FR #13967 service-start-failed",
        body=f"Session summary:\nheal\n\nLessons:\n- {LESSON}\n",
    )
    assert book == "bobiverse-fleet-ops"
    assert path == FLEET_SKILL


def test_fr13971_generic_harvest_without_install_cue_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- Invoke-BobiverseHarvest neutralizes Closes #N in bodies\n",
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr13971_intake_lesson_pr_targets_fleet_ops_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[FLEET_SKILL] = "# Fleet-ops\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: FR #13967 install recover",
            "body": f"Session summary:\nrecover\n\nLessons:\n- {LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr13971")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-fleet-ops):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert FLEET_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr13971_ensure_skill_pr_splits_install_recover_to_fleet_ops(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n"
    filer.repo_files[FLEET_SKILL] = "# Fleet\n## Harvested lessons (intake)\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[LESSON, "Neutral harvest process cue only"],
        summary="mixed intake class",
        seat="flamingo-cursor2",
        filer=filer,
        intake_id="in_ens_fr13971",
    )
    assert rec["state"] == "filed"
    assert len(filer.prs) >= 1
    fleet_prs = [
        p
        for p in filer.prs
        if any(
            str(f.get("path") or "").replace("\\", "/") == FLEET_SKILL
            for f in (p.get("files") or [])
        )
    ]
    assert fleet_prs, "install-recover lesson must open fleet-ops PR"
    assert LESSON in (fleet_prs[0].get("body") or "")


def test_fr13971_harvest_tip_wrong_book_flags_install_recover_for_harvest_path():
    assert intake._harvest_tip_bullet_wrong_book(LESSON, HARVEST_SKILL)
    assert not intake._harvest_tip_bullet_wrong_book(LESSON, FLEET_SKILL)


def test_fr13971_filter_skips_install_recover_when_fleet_has_fr13967_marker():
    filer = intake.FakeGitHubFiler()
    filer.repo_files[FLEET_SKILL] = (
        "# Fleet-ops\nRestore-BobiverseServiceAfterFailedInstall noted FR #13967\n"
    )
    kept = intake.filter_harvest_wrong_book_lessons(
        filer, REPO, "harvest", HARVEST_SKILL, [LESSON]
    )
    assert kept == []


def test_fr13971_invoke_harvest_dryrun_infers_fleet_ops_book():
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST_PS1),
            "-Repo",
            REPO,
            "-Summary",
            "FR #13967 UPDATE heal service absent",
            "-Lesson",
            LESSON,
            "-DryRun",
            "-IntakeUrl",
            "http://127.0.0.1:9/bob/v1/intake",
        ],
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "skill_book=bobiverse-fleet-ops" in proc.stdout
    assert "bobiverse-fleet-ops" in proc.stdout