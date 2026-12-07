"""FR #14044: skip harvest lesson tips after merged product MRB when post-install covers the class."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import REPO as REPO_ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]

# intake in_ens_7d54de4c87d6 / PR #14043 after MRB #14042 merged FR #14040.
AIRCV14040_LESSON = (
    "MajorUpgrade: NOT Installed alone fires FindAircInstallDir; pack needs "
    "NOT WIX_UPGRADE_DETECTED to keep fleet INSTALLDIR"
)
AIRCV14040_SUMMARY = (
    "MRB #14042 PASS FR #14040 airc MSI FindAircInstallDir gated on "
    "NOT WIX_UPGRADE_DETECTED; 9 pytest; merge gate exit 0"
)


def _filer_with_14040_on_main() -> intake.FakeGitHubFiler:
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# harvest\n"
    filer.repo_files["common/scripts/Pack-BobiverseRelease.ps1"] = (
        (REPO_ROOT / "common/scripts/Pack-BobiverseRelease.ps1").read_text(
            encoding="utf-8-sig"
        )
    )
    filer.repo_files["common/packaging/FindAircInstallDir.js"] = (
        (REPO_ROOT / "common/packaging/FindAircInstallDir.js").read_text(
            encoding="utf-8-sig"
        )
    )
    filer.repo_files["common/docs/post-install.md"] = (
        (REPO_ROOT / "common/docs/post-install.md").read_text(encoding="utf-8-sig")
    )
    filer.repo_files["common/tests/test_fr14040_airc_msi_upgrade_installdir.py"] = (
        (
            REPO_ROOT
            / "common/tests/test_fr14040_airc_msi_upgrade_installdir.py"
        ).read_text(encoding="utf-8-sig")
    )
    filer.issues.append(
        {
            "repo": REPO,
            "number": 14040,
            "title": "FR 14040",
            "body": "",
            "labels": [],
            "state": "closed",
            "url": f"https://github.com/{REPO}/issues/14040",
        }
    )
    return filer


def test_fr14044_detects_merged_airc_product_lesson():
    filer = _filer_with_14040_on_main()
    blob = f"{AIRCV14040_SUMMARY}\n{AIRCV14040_LESSON}"
    assert intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, AIRCV14040_LESSON, blob
    )
    markers = intake.merged_product_fr_covered_tip_markers(
        filer, REPO, AIRCV14040_LESSON, blob
    )
    assert "product-fr-14040" in markers
    assert any(m.startswith("product-main:") for m in markers)


def test_fr14044_intake_skips_duplicate_harvest_tip(tmp_path: Path):
    filer = _filer_with_14040_on_main()
    body = (
        f"Session summary:\n{AIRCV14040_SUMMARY}\n\n"
        f"Lessons:\n- {AIRCV14040_LESSON}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): MajorUpgrade FindAircInstallDir",
            "body": body,
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_ens_7d54de4c87d6"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("product_fr_on_main") is True
    markers = rec.get("covered_tip_markers") or []
    assert "product-fr-14040" in markers
    assert filer.prs == []


def test_fr14044_novel_product_lesson_still_files(tmp_path: Path):
    filer = _filer_with_14040_on_main()
    novel = (
        "FR-14044-only: unrelated product lesson token xyzzy-plugh "
        "must still open when not on main"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): novel only",
            "body": f"Lessons:\n- {novel}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14044_novel")
    assert rec["state"] == "filed"
    assert filer.prs