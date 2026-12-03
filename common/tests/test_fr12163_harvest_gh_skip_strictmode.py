"""FR #12163: gh-not-authenticated Ensure skip must not trip StrictMode on EnsureHarvestSkillPrLast."""
from __future__ import annotations

import os
import re
import subprocess
import textwrap
from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"


def test_fr12163_gh_not_authenticated_still_posts_harvest(tmp_path: Path):
    """Ensure-BobiverseHarvestSkillPr returns early when gh is off; caller still queues harvest."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "gh.cmd").write_text(
        textwrap.dedent(
            r"""
            @echo off
            if "%1"=="auth" if "%2"=="status" exit /b 1
            exit /b 1
            """
        ),
        encoding="ascii",
    )
    env = os.environ.copy()
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    env["BOBIVERSE_HARVEST_NO_GH_PR_LOOKUP"] = "1"
    env.pop("BOB_HARVEST_MIN_VER", None)
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST),
            "-Repo",
            "SimonBarnett/bobiverse",
            "-Book",
            "harvest",
            "-Summary",
            "FR12163 gh skip must not abort harvest under StrictMode",
            "-Lesson",
            "When gh is not authenticated, Ensure skip must leave EnsureHarvestSkillPrLast defined for the caller",
            "-OutboxDir",
            str(tmp_path / "harvest-outbox"),
            "-IntakeUrl",
            "http://127.0.0.1:9/bob/v1/intake",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
        env=env,
    )
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, out
    assert "EnsureHarvestSkillPrLast cannot be retrieved" not in out
    assert re.search(
        r"gh not authenticated \(intake path\)",
        out,
    ), "expected FR #9180 gh skip log"
    assert "QUEUED" in out or "HARVESTED" in out