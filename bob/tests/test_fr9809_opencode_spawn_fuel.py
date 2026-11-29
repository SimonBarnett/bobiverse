"""FR #9809: .NET OpenCode spawn argv + explicit fuel gate."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

DOTNET = ROOT / "bob" / "worker" / "dotnet"
PROG = DOTNET / "Program.cs"
CLI = DOTNET / "CliArgs.cs"
PATHS = DOTNET / "OpenCodePaths.cs"
FUEL = DOTNET / "OpenCodeFuel.cs"
MODEL = DOTNET / "OpenCodeModelResolve.cs"
SPAWN = DOTNET / "OpenCodeSpawn.cs"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
TESTS_DIR = DOTNET / "BobWorkerNet.Tests"


def _t(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9809_opencode_fuel_and_spawn_sources():
    for p in (PATHS, FUEL, MODEL, SPAWN):
        assert p.is_file(), f"missing {p.name}"
    fuel = _t(FUEL)
    assert "opencode.exe missing" in fuel
    assert "not implemented in bob-worker-net yet" in fuel
    assert "auth.json absent" in fuel
    assert "no usable fuel" in fuel
    spawn = _t(SPAWN)
    assert "powershell.exe" in spawn
    assert "--model" in spawn
    prog = _t(PROG)
    assert "RunSelftestOpencode" in prog
    assert "--selftest-opencode" in prog
    assert "SelftestOpencode" in _t(CLI)


def test_fr9809_dotnet_tests_present():
    assert (TESTS_DIR / "OpenCodeFuelTests.cs").is_file()
    assert (TESTS_DIR / "OpenCodeModelTests.cs").is_file()
    assert (TESTS_DIR / "OpenCodeSpawnTests.cs").is_file()
    assert "free exhausted" in _t(TESTS_DIR / "OpenCodeFuelTests.cs")


def test_fr9809_docs_and_workflow_selftest():
    docs = _t(DOCS)
    assert "9809" in docs or "OpenCode" in docs
    assert "--selftest-opencode" in docs
    wf = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
    assert "--selftest-opencode" in wf.read_text(encoding="utf-8")