"""AIRC-CS-01 / FR #11049: .NET OWN_PROCESS service skeleton CI pins."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-airc-service-net.yml"
BUILD = ROOT / "airc" / "scripts" / "Build-AircServiceNet.ps1"
SCM_TEST = ROOT / "airc" / "scripts" / "Test-AircServiceNetScm.ps1"
CSPROJ = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.csproj"
SERVICE = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNetHost.cs"
PROGRAM = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Program.cs"
CLI = ROOT / "airc" / "dotnet" / "AircServiceNet" / "ServiceCli.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11049_project_is_net8_windows_service():
    assert CSPROJ.is_file(), "missing airc/dotnet/AircServiceNet/AircServiceNet.csproj"
    text = _t(CSPROJ)
    assert 'Sdk="Microsoft.NET.Sdk"' in text
    assert "<TargetFramework>net8.0-windows</TargetFramework>" in text
    assert "<AssemblyName>airc-service-net</AssemblyName>" in text
    assert "System.ServiceProcess.ServiceController" in text
    assert "PublishSingleFile" not in text or "false" in text.lower()
    assert "<SelfContained>true</SelfContained>" in text
    assert "<RuntimeIdentifier>win-x64</RuntimeIdentifier>" in text
    assert "AgentIrc" not in text


def test_fr11049_service_source_empty_own_process():
    assert SERVICE.is_file()
    text = _t(SERVICE)
    assert ": ServiceBase" in text
    assert "AutoLog" in text and "false" in text.lower()
    assert "OnStart" in text
    assert "OnStop" in text
    assert "SetServiceStatus" not in text
    assert "Process.Start" not in text
    assert "new Thread" not in text and "Task.Run" not in text


def test_fr11049_program_cli_modes():
    assert PROGRAM.is_file()
    assert CLI.is_file()
    prog = _t(PROGRAM)
    cli = _t(CLI)
    assert "ServiceCli" in prog
    assert "--service" in cli
    assert "--selftest" in cli
    assert "--version" in cli
    assert "--help" in cli
    assert "AircNet" in cli
    assert "selftest: all passed" in prog


def test_fr11049_program_wires_service_base_run():
    """MRB #11158: --service must enter ServiceBase.Run (OWN_PROCESS SCM handler)."""
    prog = _t(PROGRAM)
    assert "if (cli.Service)" in prog
    assert "ServiceBase.Run" in prog
    assert "AircServiceNetHost" in prog


def test_fr11049_build_script_dotnet_not_pyinstaller():
    assert BUILD.is_file()
    text = _t(BUILD)
    lower = text.lower()
    assert "dotnet" in lower
    assert "publish" in lower
    assert "pip install pyinstaller" not in lower
    assert "nssm.exe" not in lower
    assert "AircServiceNet.csproj" in text
    assert "SourceRevisionId" in text or "SourceCommit" in text


def test_fr11049_scm_lifecycle_script_own_process_and_7039():
    assert SCM_TEST.is_file()
    text = _t(SCM_TEST)
    # Must not touch live production service names.
    assert "AircConsole" in text
    assert "'type=', 'own'" in text or "type=', 'own'" in text
    assert "7039" in text
    assert "queryex" in text.lower()
    assert "finally" in text.lower()
    assert re.search(r"30", text), "30s RUNNING poll"


def test_fr11049_ci_workflow_isolated_dotnet_build():
    assert WF.is_file(), "missing .github/workflows/build-airc-service-net.yml"
    text = _t(WF)
    lower = text.lower()
    assert "name: build-airc-service-net" in text
    assert "runs-on: windows-latest" in text
    assert "setup-dotnet@v4" in text
    assert "8.0.x" in text
    assert "Build-AircServiceNet.ps1" in text
    assert "Test-AircServiceNetScm.ps1" in text
    assert "test_airc_cs01_service_net_ci.py" in text
    assert "upload-artifact@v4" in text
    assert "airc-service-net" in text
    assert "persist-credentials: false" in text
    assert "workflow_dispatch" in text
    assert "pip install pyinstaller" not in lower
    assert "build-airc.ps1" not in lower
    assert "nssm.exe" not in lower