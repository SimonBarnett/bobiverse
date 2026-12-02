"""FR #11742: ensure-skill-pr stderr must not abort harvest under StrictMode."""
from __future__ import annotations

import os
import re
import subprocess
import textwrap
from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"


def test_fr11742_script_hardens_native_python_stderr():
    text = HARVEST.read_text(encoding="utf-8-sig")
    assert "FR #11742" in text
    assert re.search(
        r"EnsureHarvestSkillPrLast\s*=\s*\$null",
        text,
    ), "must initialise EnsureHarvestSkillPrLast before ensure-skill-pr"
    block = text.split("function Ensure-BobiverseHarvestSkillPr", 1)[1]
    block = block.split("function ", 1)[0]
    assert re.search(
        r"ErrorActionPreference\s*=\s*'Continue'",
        block,
    ), "native python stderr must not become a terminating error under Stop"


def test_fr11742_ensure_traceback_still_posts_harvest(tmp_path: Path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "gh.cmd").write_text(
        textwrap.dedent(
            r"""
            @echo off
            if "%1"=="auth" if "%2"=="status" exit /b 0
            if "%1"=="pr" if "%2"=="list" (
              echo []
              exit /b 0
            )
            exit /b 1
            """
        ),
        encoding="ascii",
    )
    (bindir / "python.cmd").write_text(
        textwrap.dedent(
            r"""
            @echo off
            if /I not "%~2"=="ensure-skill-pr" exit /b 0
            echo Traceback (most recent call last): 1>&2
            echo   File "intake.py", line 1, in ensure_skill_pr 1>&2
            echo RuntimeError: boom 1>&2
            exit /b 1
            """
        ),
        encoding="ascii",
    )
    intake_py = ROOT / "common" / "scripts" / "intake.py"
    fake_intake = tmp_path / "intake.py"
    fake_intake.write_text(
        f'print("redirected from {intake_py.name}")\n',
        encoding="utf-8",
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
            "FR11742 ensure-skill-pr stderr must not abort harvest",
            "-Lesson",
            "Under StrictMode, python traceback on ensure-skill-pr must not block the intake POST",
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
        r"(WARN FR #9180 Ensure-BobiverseHarvestSkillPr exit=|"
        r"WARN FR #9180 Ensure-BobiverseHarvestSkillPr:)",
        out,
    )
    assert "QUEUED" in out or "HARVESTED" in out