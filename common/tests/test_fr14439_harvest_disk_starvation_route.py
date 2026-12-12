"""FR #14439: harvest promote routes disk_starvation monitor lessons to jeeves disk-starvation book."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
import intake  # noqa: E402

REPO = "SimonBarnett/bobiverse"
DISK_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-agent-disk-starvation/SKILL.md"
DISK_LESSON = (
    "When disk intake lacks require_machine, disk_starvation must parse _source machine "
    "footer and machine C: title with is_disk_intake_issue_blob guard before FR #14109 probe."
)


def test_fr14439_resolve_disk_starvation_book():
    body = f"Lessons:\n- {DISK_LESSON}\n"
    book = intake.infer_skill_book_from_text(body=body)
    assert book == "bobiverse-jeeves-agent-disk-starvation"
    soft = intake.infer_soft_harvest_override(body=body)
    assert soft == "bobiverse-jeeves-agent-disk-starvation"
    resolved, path = intake.resolve_skill_book(
        skill_book="harvest", title="harvest tip", body=body, repo=REPO
    )
    assert resolved == "bobiverse-jeeves-agent-disk-starvation"
    assert path.replace("\\", "/") == DISK_SKILL


def test_fr14439_ensure_harvest_stamp_routes_disk_skill(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[DISK_SKILL] = "# disk-starvation\n\n## Harvested lessons (intake)\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path="",
        lessons=[DISK_LESSON],
        summary="disk_starvation monitor intake machine parse (FR #14431)",
        filer=filer,
        intake_id="in_fr14439_route",
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-jeeves-agent-disk-starvation"
    assert filer.prs, "expected lesson PR on disk-starvation book"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-jeeves-agent-disk-starvation):")
    paths = [str(f.get("path") or "").replace("\\", "/") for f in (pr.get("files") or [])]
    assert DISK_SKILL in paths


def test_fr14439_invoke_harvest_ps1_pins():
    text = (ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "FR #14439" in text
    assert "bobiverse-jeeves-agent-disk-starvation" in text