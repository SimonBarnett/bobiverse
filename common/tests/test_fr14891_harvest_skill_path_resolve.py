"""FR #14891: harvest promote must file resolve_skill_book paths (no common/ stubs)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
import intake  # noqa: E402

REPO = "SimonBarnett/bobiverse"
DISK_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-agent-disk-starvation/SKILL.md"
COMMON_STUB = "common/.grok/skills/bobiverse-jeeves-agent-disk-starvation/SKILL.md"
DISK_LESSON = (
    "When disk remediator leaves C: under MinFreeGB, truncate NVIDIA NvBackend backend.log "
    "if multi-GB; SeatDisk skips NVIDIA trees. disk_starvation can stay ok with no give-up rows."
)


def test_fr14891_resolve_full_path_rejects_common_stub():
    book, path = intake.resolve_skill_book(
        skill_book=COMMON_STUB,
        title="harvest tip",
        body=f"Lessons:\n- {DISK_LESSON}\n",
        repo=REPO,
    )
    assert book == "bobiverse-jeeves-agent-disk-starvation"
    assert path.replace("\\", "/") == DISK_SKILL


def test_fr14891_canonical_harvest_skill_book_path_redirects_stub():
    book, path = intake.canonical_harvest_skill_book_path(
        "bobiverse-jeeves-agent-disk-starvation",
        COMMON_STUB,
        repo=REPO,
        title="harvest",
        body=f"Lessons:\n- {DISK_LESSON}\n",
    )
    assert book == "bobiverse-jeeves-agent-disk-starvation"
    assert path == DISK_SKILL


def test_fr14891_ensure_harvest_skill_pr_uses_jeeves_path(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[DISK_SKILL] = "# disk-starvation\n\n## Harvested lessons (intake)\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-jeeves-agent-disk-starvation",
        skill_path=COMMON_STUB,
        lessons=[DISK_LESSON],
        summary="NvBackend truncate when remediator leaves C: low (FR #14891)",
        filer=filer,
        intake_id="in_fr14891_route",
    )
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    paths = [str(f.get("path") or "").replace("\\", "/") for f in (pr.get("files") or [])]
    assert DISK_SKILL in paths
    assert COMMON_STUB not in paths


def test_fr14891_invoke_harvest_ps1_pins():
    text = (ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "FR #14891" in text
    assert "canonical_harvest_skill_book_path" not in text