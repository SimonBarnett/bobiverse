"""FR #11257: SCM ImagePath IRC switches must not fail Main; OnStart reads process cmdline."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CLI = ROOT / "airc" / "dotnet" / "AircServiceNet" / "ServiceCli.cs"
HOST = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNetHost.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11257_service_cli_skips_imagepath_irc_switches():
    text = _t(CLI)
    assert "IsImagePathIrcSwitch" in text
    assert "SkipImagePathSwitch" in text
    assert "--home" in text or "home" in text


def test_fr11257_onstart_uses_process_command_line():
    text = _t(HOST)
    assert "GetCommandLineArgs" in text
    assert "OnStart" in text