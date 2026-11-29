"""FR #9973: AgentIrc.dll package scaffold + path-filtered CI pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-agentirc.yml"
CSPROJ = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.csproj"
TEST_CSPROJ = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "AgentIrc.Tests.csproj"
README = ROOT / "bob" / "dotnet" / "AgentIrc" / "README.md"
PACKAGE_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrcPackage.cs"
VISION = ROOT / "bob" / "docs" / "feature-request-agentirc-2026-11-25.md"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9973_class_library_net8():
    assert CSPROJ.is_file(), "missing AgentIrc.csproj"
    text = _t(CSPROJ)
    assert 'Sdk="Microsoft.NET.Sdk"' in text
    assert "<TargetFramework>net8.0</TargetFramework>" in text
    assert "<AssemblyName>AgentIrc</AssemblyName>" in text
    assert "<PackageId>Bobiverse.AgentIrc</PackageId>" in text
    assert "<OutputType>" not in text, "must be class library not Exe"
    assert "AgentIrc.Tests" in text


def test_fr9973_tests_project_exists():
    assert TEST_CSPROJ.is_file()
    text = _t(TEST_CSPROJ)
    assert "xunit" in text
    assert "AgentIrc.csproj" in text


def test_fr9973_readme_documents_vendor_path():
    assert README.is_file()
    text = _t(README)
    assert "AgentIrc.dll" in text
    assert "bob/dotnet/AgentIrc" in text
    assert "Bobiverse.AgentIrc" in text
    assert "#9977" in text or "bob-worker" in text.lower()


def test_fr9973_scaffold_public_marker():
    assert PACKAGE_CS.is_file()
    text = _t(PACKAGE_CS)
    assert "AgentIrcPackage" in text
    assert "9973" in text


def test_fr9973_ci_workflow_path_filtered_matrix():
    assert WF.is_file()
    text = _t(WF)
    assert "name: build-agentirc" in text
    assert "bob/dotnet/AgentIrc" in text
    assert "setup-dotnet@v4" in text
    assert "ubuntu-latest" in text
    assert "windows-latest" in text
    assert "AgentIrc.Tests" in text
    assert "AgentIrc.dll" in text
    assert "bob/tests/test_fr9973_agentirc_scaffold_ci.py" in text
    assert VISION.is_file()