"""jeeves.exe is the IRC client. webhooks.exe is the API and webhook service."""
from __future__ import annotations

from repo_layout import ROOT


def test_two_exes_two_workflows():
    chair = (ROOT / ".github" / "workflows" / "build-jeeves.yml").read_text(encoding="utf-8")
    hooks = (ROOT / ".github" / "workflows" / "build-webhooks-exe.yml").read_text(encoding="utf-8")
    build_hooks = (ROOT / "jeeves" / "scripts" / "Build-Webhooks.ps1").read_text(encoding="utf-8")
    install = (ROOT / "jeeves" / "scripts" / "Install-Jeeves.ps1").read_text(encoding="utf-8")
    assert "name: build-jeeves\n" in chair
    assert "name: build-webhooks-exe\n" in hooks
    assert "$pyArgs" in build_hooks
    assert "$args" not in build_hooks
    assert "--name', 'webhooks'" in build_hooks or "--name', 'webhooks'" in build_hooks.replace('"', "'")
    assert "build-webhooks-exe:" in (ROOT / ".github" / "workflows" / "build-jeeves-webhooks.yml").read_text(encoding="utf-8")
    assert "webhooks.exe" in build_hooks
    assert "jeeves.exe" not in build_hooks.split("Does not build jeeves.exe")[-1]
    assert "webhooks\\webhooks.exe" in install
    assert "IRC client" in install
    entry = (ROOT / "common" / "scripts" / "webhooks_main.py").read_text(encoding="utf-8")
    assert "Not the IRC chair" in entry
    assert "irc_agent" not in entry


def test_freeze_lists_pyodbc_for_webhooks():
    freeze = (ROOT / "common" / "requirements-freeze.txt").read_text(encoding="utf-8")
    build_hooks = (ROOT / "jeeves" / "scripts" / "Build-Webhooks.ps1").read_text(encoding="utf-8")
    assert "pyodbc>=" in freeze
    assert "'pyodbc'" in build_hooks or '"pyodbc"' in build_hooks
    assert "assert_jeeves_pyodbc_embed" in build_hooks


def test_build_webhooks_uses_filehash_bootstrap_not_raw_cmdlet():
    """MRB #7550 / FIX #11543: pack-time freeze must hash without Get-FileHash cmdlet."""
    build_hooks = (ROOT / "jeeves" / "scripts" / "Build-Webhooks.ps1").read_text(encoding="utf-8")
    assert "Bobiverse-FetchHelpers.ps1" in build_hooks
    assert "Get-BobiverseFileSha256" in build_hooks
    assert "Get-FileHash" not in build_hooks


def test_pack_stages_webhooks_exe_for_install_contract():
    pack = (ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1").read_text(encoding="utf-8")
    install = (ROOT / "jeeves" / "scripts" / "Install-Jeeves.ps1").read_text(encoding="utf-8")
    assert "Build-Webhooks.ps1" in pack
    assert r"webhooks\webhooks.exe" in pack or "webhooks\\webhooks.exe" in pack
    assert "webhooks\\webhooks.exe" in install
    assert "SkipWebhooksExe" in pack
