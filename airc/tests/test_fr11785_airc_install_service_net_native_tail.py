"""FR #11785: service-net SCM ImagePath must not carry capability switches Main rejects."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"
SERVICE_CLI = ROOT / "airc" / "dotnet" / "AircServiceNet" / "ServiceCli.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _native_tail_block(install: str) -> str:
    start = install.index("# FR #11631 / #3834:")
    end = install.index("# FR #1546 / FR #4015:", start)
    return install[start:end]


def test_fr11785_install_documents_service_net_imagepath_whitelist():
    t = _t(INSTALL)
    assert "FR #11785" in t


def test_fr11785_service_net_native_tail_omits_unsupported_capability_switches():
    block = _native_tail_block(_t(INSTALL))
    idx = block.index("# FR #11785:")
    branch_open = block.index("if ($useAircServiceNet) {", idx)
    branch_close = block.index("} else {", branch_open)
    svc_branch = block[branch_open:branch_close]
    assert "--home" in svc_branch
    assert "--password-file" in svc_branch
    forbidden = (
        "--auth-mode",
        "--shell-mode",
        "--jobs",
        "--update",
        "--extension",
        "--require-account",
        "--accounts",
    )
    for tok in forbidden:
        assert tok not in svc_branch, f"service-net native tail must not include {tok}"


def test_fr11785_pyinstaller_native_tail_may_still_carry_capabilities():
    block = _native_tail_block(_t(INSTALL))
    legacy_start = block.index("} else {", block.index("# FR #11785:"))
    legacy_end = block.index("# FR #11771:", legacy_start)
    legacy_branch = block[legacy_start:legacy_end]
    assert "--auth-mode" in legacy_branch
    assert "--update" in legacy_branch


def test_fr11785_service_cli_whitelist_excludes_auth_mode():
    cli = _t(SERVICE_CLI)
    assert "auth-mode" not in cli
    assert "ImagePathIrcValues" in cli