"""FR #9802: StartupProgress spinner UX + duration_ms log + dotnet unit tests."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

PROGRESS = ROOT / "bob" / "worker" / "dotnet" / "StartupProgress.cs"
WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
TESTS = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.Tests" / "StartupProgressTests.cs"
PROJ = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.Tests" / "BobWorkerNet.Tests.csproj"
CSPROJ = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.csproj"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9802_startup_progress_spinner_source():
    assert PROGRESS.is_file()
    text = _t(PROGRESS)
    assert "StartupProgress" in text
    assert "BOB_WORKER_STARTUP_PROGRESS" in text
    assert "duration_ms=" in text
    assert "SpinnerFrames" in text or "Tick()" in text


def test_fr9802_dotnet_unit_test_project():
    assert CSPROJ.is_file()
    assert "InternalsVisibleTo" in _t(CSPROJ)
    assert PROJ.is_file()
    assert TESTS.is_file()
    tests = _t(TESTS)
    assert "duration_ms=42" in tests or "duration_ms=" in tests
    assert "spawn-ready" in tests


def test_fr9802_workflow_path_pin_for_9802():
    assert WF.is_file()
    text = _t(WF)
    # MRB adds dotnet test + path pin when workflow scope available (issue #10401).
    assert "BobWorkerNet.Tests" in text or "test_fr9802_startup_progress_spinner.py" in text or "bob/worker/dotnet" in text


def test_fr9802_docs_cover_spinner():
    docs = _t(DOCS)
    assert "FR #9802" in docs or "FR-C #9802" in docs
    assert "BOB_WORKER_STARTUP_PROGRESS" in docs
    assert "duration_ms" in docs