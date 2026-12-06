"""FR #13789: harvest-priority-skills tips route to SimonBarnett/priority-mcp, not bobiverse common."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import intake
from repo_layout import ROOT

HARVEST_PS1 = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"

PRIORITY_BUILD_LESSON = (
    "FR13789 routing pin: harvest-priority-skills tips target priority-mcp "
    ".grok/skills/harvest-priority-skills/SKILL.md not bobiverse common"
)


def test_fr13789_resolve_skill_book_explicit_book_product_path():
    book, path = intake.resolve_skill_book(
        skill_book="harvest-priority-skills",
        title="lesson(harvest-priority-skills): flamingo build",
        body=f"Lessons:\n- {PRIORITY_BUILD_LESSON}\n",
        repo="SimonBarnett/bobiverse",
    )
    assert book == "harvest-priority-skills"
    assert path.replace("\\", "/") == ".grok/skills/harvest-priority-skills/SKILL.md"
    assert "common/.grok/skills/harvest-priority-skills" not in path.replace("\\", "/")


def test_fr13789_rewrite_harvest_repo_priority_skills():
    assert (
        intake.rewrite_harvest_repo_for_skill_book(
            "SimonBarnett/bobiverse", "harvest-priority-skills"
        )
        == "SimonBarnett/priority-mcp"
    )
    assert (
        intake.rewrite_harvest_repo_for_skill_book(
            "SimonBarnett/priority-mcp", "harvest-priority-skills"
        )
        == "SimonBarnett/priority-mcp"
    )


def test_fr13789_lesson_owner_repo_from_book_cue():
    own = intake.lesson_owner_repo(
        title="harvest: priority build pin",
        body="Lessons:\n- build playbook\n",
        source='book=`harvest-priority-skills` ver=`-`',
    )
    assert own.repo == "SimonBarnett/priority-mcp"
    assert own.missing is False


def test_fr13789_ensure_skill_pr_routes_priority_mcp(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[".grok/skills/harvest-priority-skills/SKILL.md"] = (
        "---\nname: harvest-priority-skills\n---\n"
    )
    out = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo="SimonBarnett/bobiverse",
        book="harvest-priority-skills",
        skill_path=".grok/skills/harvest-priority-skills/SKILL.md",
        lessons=[PRIORITY_BUILD_LESSON],
        summary="FR13789 routing pin",
        filer=filer,
        intake_id="in_fr13789_routing",
    )
    assert out.get("state") == "filed", out
    assert filer.prs, "expected draft PR on priority-mcp"
    pr = filer.prs[-1]
    assert pr["repo"] == "SimonBarnett/priority-mcp"
    paths = {f["path"] for f in pr.get("files") or []}
    assert ".grok/skills/harvest-priority-skills/SKILL.md" in paths
    assert not any("common/.grok/skills/harvest-priority-skills" in p for p in paths)


def _dry_run_explicit_book() -> tuple[dict | None, str]:
    args = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(HARVEST_PS1),
        "-Repo",
        "SimonBarnett/bobiverse",
        "-Book",
        "harvest-priority-skills",
        "-Summary",
        "FR13789 DryRun explicit harvest-priority-skills book",
        "-Lesson",
        PRIORITY_BUILD_LESSON,
        "-DryRun",
    ]
    run = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
        env=os.environ.copy(),
    )
    text = (run.stdout or "") + "\n" + (run.stderr or "")
    assert run.returncode == 0, text[-3000:]
    start, end = text.find("{"), text.rfind("}")
    payload = None
    if start >= 0 and end > start:
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            payload = None
    return payload, text


def test_fr13789_harvest_ps1_dryrun_explicit_book():
    payload, text = _dry_run_explicit_book()
    assert payload is not None, text[-2000:]
    assert payload["repo"] == "SimonBarnett/priority-mcp", text[-1500:]
    src = payload.get("source") or {}
    assert src.get("skill_book") == "harvest-priority-skills"
    path = str(src.get("skill_book_path") or "")
    assert path.replace("\\", "/") == ".grok/skills/harvest-priority-skills/SKILL.md"
    assert "common/.grok/skills/harvest-priority-skills" not in path.replace("\\", "/")