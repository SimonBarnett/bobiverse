"""FR #14629: plan-mcp harvest with Bob tooling repo split must not trip StrictMode."""

from __future__ import annotations

import os
import re
import subprocess
import textwrap
from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"


def test_fr14629_plan_mcp_bob_tooling_split_gh_skip_posts_harvest(tmp_path: Path):
    """FR #3189/#3959 split on plan-mcp after bob-worker cues; gh off must still harvest."""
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
    outbox = tmp_path / "harvest-outbox"
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST),
            "-Repo",
            "SimonBarnett/plan-mcp",
            "-Summary",
            "Plan harvest session",
            "-Lesson",
            "bob-worker done-miss GIVEUP after ACK with no PR",
            "-OutboxDir",
            str(outbox),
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
    assert re.search(r"FR #3189/#3959 split:.*plan-mcp", out), out[-2500:]
    assert "EnsureHarvestSkillPrLast cannot be retrieved" not in out
    assert re.search(r"gh not authenticated \(intake path\)", out), out[-2500:]
    assert "QUEUED" in out or "HARVESTED" in out, out[-2500:]