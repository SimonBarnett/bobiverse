"""MRB #11343 hostile: lagging bundle re-appends on-main harvest tips + MSI wrong book."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok/skills/harvest/SKILL.md"
REPO = "SimonBarnett/bobiverse"

MSI_TIP = "<!-- harvest-tip:intake-in_ens_66bbefb0d653 -->"
MSI_LESSON = (
    "MSI RunInstall: Copy-BobiverseVersion must honour -MsiProductVersion "
    "and must not clobber InstallRoot\\VERSION"
)
ALREADY_MAIN_TIPS = (
    "<!-- harvest-tip:intake-in_ens_3dadf5796e23 -->",
    "<!-- harvest-tip:intake-in_ens_f2498769396b -->",
    "<!-- harvest-tip:intake-in_ens_45577c1b476c -->",
)
B878_TIP = "<!-- harvest-tip:intake-in_ens_b878b82a4152 -->"


def test_mrb11343_harvest_must_not_park_msi_copy_version_tip():
    """MRB #2963 / fleet-ops FR #2948: MSI Copy-BobiverseVersion belongs in fleet-ops."""
    text = HARVEST.read_text(encoding="utf-8")
    assert MSI_TIP not in text
    assert MSI_LESSON not in text


def test_mrb11343_branch_keeps_main_post11344_protect_harvest_tip():
    """PR #11344 landed Protect-HarvestBodyClosesKeywords; lagging intake must not drop it."""
    text = HARVEST.read_text(encoding="utf-8")
    assert B878_TIP in text


def test_mrb11343_intake_skips_msi_bundle_when_fleet_ops_and_main_cover(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_harvest = HARVEST.read_text(encoding="utf-8")
    filer.repo_files[intake.SKILL_BOOK_PATHS["harvest"]] = main_harvest
    fleet_path = intake.SKILL_BOOK_PATHS["bobiverse-fleet-ops"]
    filer.repo_files[fleet_path] = (ROOT / fleet_path.replace("/", "\\")).read_text(
        encoding="utf-8"
    )
    lessons = [
        MSI_LESSON,
        "Install-Airc QuietExec: quote SetInstallCmd paths on WinPS 5.1 (FR #3741).",
        "Clear-BobiverseSeatDisk -Reclaim runs before capacity intake when JobWorktrees leaves FreeGB low.",
        "Invoke-BobiverseHarvest neutralizes Closes #N in harvest tip bodies (FR #4371).",
    ]
    body = "Session summary:\nre-bundle\n\nLessons:\n" + "\n".join(f"- {x}" for x in lessons) + "\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: lagging four-tip bundle",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Ensure-BobiverseHarvestSkillPr"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_66bbefb0d653")
    assert rec["state"] == "lesson_already_covered"
    assert filer.prs == []


def test_mrb11343_intake_skips_triple_already_on_main(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    main_harvest = HARVEST.read_text(encoding="utf-8")
    filer.repo_files[intake.SKILL_BOOK_PATHS["harvest"]] = main_harvest
    lessons = [
        "Install-Airc QuietExec: quote SetInstallCmd paths on WinPS 5.1 (FR #3741).",
        "Clear-BobiverseSeatDisk -Reclaim runs before capacity intake when JobWorktrees leaves FreeGB low.",
        "Invoke-BobiverseHarvest neutralizes Closes #N in harvest tip bodies (FR #4371).",
    ]
    body = "Session summary:\nre-bundle\n\nLessons:\n" + "\n".join(f"- {x}" for x in lessons) + "\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: re-bundle on-main tips",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Ensure-BobiverseHarvestSkillPr"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_45577c1b476c")
    assert rec["state"] == "lesson_already_covered"
    assert filer.prs == []


def test_mrb11343_no_new_duplicate_harvest_tip_anchors_vs_main():
    import subprocess

    main = subprocess.check_output(
        ["git", "show", "origin/main:common/.grok/skills/harvest/SKILL.md"],
        text=True,
        cwd=str(ROOT),
    )
    head = HARVEST.read_text(encoding="utf-8")
    dup = intake.harvest_tip_anchors_newly_duplicated(main, head)
    assert dup == [], dup
