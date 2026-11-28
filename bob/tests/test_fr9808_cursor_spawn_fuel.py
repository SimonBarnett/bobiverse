"""FR #9808: .NET Cursor spawn argv + explicit si@ntsa.uk fuel gate."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

DOTNET = ROOT / "bob" / "worker" / "dotnet"
PROG = DOTNET / "Program.cs"
CLI = DOTNET / "CliArgs.cs"
PATHS = DOTNET / "CursorPaths.cs"
FUEL = DOTNET / "CursorFuel.cs"
SPAWN = DOTNET / "CursorSpawn.cs"
WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
TESTS = DOTNET / "BobWorkerNet.Tests" / "CursorFuelTests.cs"


def _t(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9808_cursor_fuel_and_spawn_sources():
    for p in (PATHS, FUEL, SPAWN):
        assert p.is_file(), f"missing {p.name}"
    fuel = _t(FUEL)
    assert "si@ntsa.uk" in fuel
    assert "agent.cmd missing" in fuel
    assert "not implemented in bob-worker-net yet" in fuel
    assert "MarchHare tokens exhausted" in fuel
    spawn = _t(SPAWN)
    assert "--trust" in spawn and "--force" in spawn and "--approve-mcps" in spawn
    assert "powershell.exe" in spawn
    prog = _t(PROG)
    assert "RunSelftestCursor" in prog
    assert "--selftest-cursor" in prog
    assert "SelftestCursor" in _t(CLI)


def test_fr9808_dotnet_tests_present():
    assert TESTS.is_file()
    assert "remaining=0" in _t(TESTS)


def test_fr9808_docs_and_workflow_paths():
    docs = _t(DOCS)
    assert "FR #9808" in docs or "9808" in docs
    assert WF.is_file()
    text = _t(WF)
    assert "bob/worker/dotnet" in text
    assert "--selftest-cursor" in text
    assert "BobWorkerNet.Tests" in text