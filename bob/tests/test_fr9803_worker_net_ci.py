"""FR #9803: worker-net CI runs dotnet test + fuel self-test on published exe."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
TEST_PROJ = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.Tests" / "BobWorkerNet.Tests.csproj"
PROGRAM = ROOT / "bob" / "worker" / "dotnet" / "Program.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9803_workflow_runs_dotnet_test_fuel():
    assert TEST_PROJ.is_file(), "missing BobWorkerNet.Tests.csproj"
    text = _t(WF)
    assert "dotnet test" in text
    assert "BobWorkerNet.Tests.csproj" in text
    assert "setup-dotnet@v4" in text
    assert "--self-test-fuel" in text
    assert "test_fr9803_worker_net_ci.py" in text
    assert "test_fr9803_worker_net_fuel.py" in text


def test_fr9803_program_exposes_fuel_self_test():
    assert PROGRAM.is_file()
    src = _t(PROGRAM)
    assert "--self-test-fuel" in src
    assert "FuelSelfTest" in src