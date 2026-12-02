"""FR #11628: Install-AircConsole health step requires airc.exe --connect-selftest."""
from __future__ import annotations

from repo_layout import ROOT

INSTALL_CONSOLE = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"


def test_fr11628_install_console_invokes_connect_selftest():
    t = INSTALL_CONSOLE.read_text(encoding="utf-8-sig")
    assert "--connect-selftest" in t
    assert "AIRC_SELFTEST" in t


def test_fr11628_build_arg_parser_accepts_connect_selftest():
    import airc_console_service as svc

    args = svc.build_arg_parser().parse_args(["--connect-selftest", "--host", "127.0.0.1", "--port", "6697"])
    assert args.connect_selftest is True