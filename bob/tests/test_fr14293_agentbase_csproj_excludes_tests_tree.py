"""FR #14293: agentBase.csproj must not glob compile tests/AgentBase.Tests (xunit)."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSPROJ = ROOT / "agentBase" / "agentBase.csproj"


def test_fr14293_agentbase_csproj_excludes_tests_tree_globs():
    text = CSPROJ.read_text(encoding="utf-8")
    for kind in ("Compile", "Content", "EmbeddedResource", "None"):
        assert f'<{kind} Remove="tests/**" />' in text, (
            f"missing {kind} Remove for tests/** in agentBase.csproj"
        )
    for nested in ("AgentBase.Console/**", "AgentBase.Core/**"):
        assert f'<Compile Remove="{nested}" />' in text


def test_fr14293_agentbase_csproj_builds_without_tests_glob():
    proc = subprocess.run(
        [
            "dotnet",
            "build",
            str(CSPROJ),
            "-c",
            "Release",
            "--verbosity",
            "minimal",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr