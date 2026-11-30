"""FR #10030 / AIRC-HIDE-06: airc MSI installs beside the MSI + verbose log defaults there."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from repo_layout import REPO

PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
FIND_JS = REPO / "common" / "packaging" / "FindAircInstallDir.js"
COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
UPDATE = REPO / "common" / "scripts" / "Update-BobiverseService.ps1"
INSTALL_AIRC = REPO / "airc" / "scripts" / "Install-Airc.ps1"
CORE = REPO / "airc" / "scripts" / "airc_network_installer" / "core.py"
DOWNLOADS = REPO / "jeeves" / "www" / "irc-ntsa" / "downloads" / "index.html"
WIN = sys.platform == "win32"


def _js(tmp_path: Path, body: str, env: dict | None = None) -> str:
    script = tmp_path / "run.js"
    prefix = (
        "// <msie:win32>\n"
        + textwrap.dedent(
            f"""
            var fso = new ActiveXObject('Scripting.FileSystemObject');
            var shell = new ActiveXObject('WScript.Shell');
            """
        )
    )
    script.write_text(prefix + body + "\n", encoding="utf-8")
    e = {**os.environ, **(env or {})}
    r = subprocess.run(
        ["cscript", "//nologo", str(script)],
        capture_output=True,
        text=True,
        timeout=30,
        env=e,
        cwd=str(FIND_JS.parent),
    )
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout.strip().splitlines()[-1].strip()


@pytest.mark.skipif(not WIN, reason="JScript CA twin needs cscript")
def test_fr10030_installdir_from_msi_database_path(tmp_path):
    payload = FIND_JS.read_text(encoding="utf-8-sig")
    tail = payload[payload.find("function bobParentDirWithSlash") :]
    got = _js(
        tmp_path,
        tail
        + "\nWScript.Echo(bobAircInstallDirFromDatabase('D:\\\\drops\\\\airc-1.0.0.msi'));",
    )
    assert got.lower() == "d:\\drops\\"


def test_fr10030_pack_airc_wix_uses_msi_folder_not_airoot():
    t = PACK.read_text(encoding="utf-8-sig")
    assert "FindAircInstallDir" in t and 'JScriptCall="FindAircInstallDir"' in t
    assert "FindAircInstallDir.js" in t
    assert 'CustomAction Id="FindAiRoot"' in t  # bob/jeeves unchanged
    assert "$installDirFromBlock = if ($Name -eq 'airc')" in t
    airc_branch = t.split("$installDirFromBlock = if ($Name -eq 'airc') {", 1)[1].split("} else {", 1)[0]
    assert "FindAircInstallDir" in airc_branch
    assert "SetInstallDirFromAiRoot" not in airc_branch
    assert "FindAiRoot" not in airc_branch


def test_fr10030_common_resolve_verbose_log_beside_msi():
    t = COMMON.read_text(encoding="utf-8-sig")
    assert "function Get-BobiverseAircMsiVerboseLogPath" in t
    assert "airc-install.log" in t


def test_fr10030_updater_airc_uses_msi_folder_log():
    t = UPDATE.read_text(encoding="utf-8-sig")
    assert "Get-BobiverseAircMsiVerboseLogPath" in t


def test_fr10030_network_installer_default_log_beside_msi():
    t = CORE.read_text(encoding="utf-8")
    assert "def airc_msi_verbose_log_path" in t
    sys.path.insert(0, str(REPO / "airc" / "scripts"))
    try:
        from airc_network_installer.core import airc_msi_verbose_log_path

        assert airc_msi_verbose_log_path(r"D:\drop\airc-1.0.0.msi") == r"D:\drop\airc-install.log"
    finally:
        sys.path.pop(0)


def test_fr10030_downloads_snippet_documents_lstarv_beside_msi():
    html = DOWNLOADS.read_text(encoding="utf-8")
    assert "/l*v" in html
    assert "airc-install.log" in html


def test_fr10030_install_airc_synopsis_drop_folder():
    head = INSTALL_AIRC.read_text(encoding="utf-8-sig")[:800]
    assert "MSI folder" in head or "drop-folder" in head.lower() or "drop folder" in head.lower()