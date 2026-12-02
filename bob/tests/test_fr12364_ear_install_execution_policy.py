"""FR #12364: Restricted/RemoteSigned hosts must run Install-BobEarExe under Bypass -File."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from repo_layout import ROOT

INSTALL_PS1 = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
INSTALL_CMD = ROOT / "bob" / "scripts" / "Install-BobEarExe.cmd"
ARTIFACT = ROOT / "bob" / "scripts" / "Install-BobEarArtifact.ps1"
FLAMINGO = ROOT / "bob" / "scripts" / "flamingo" / "Install-FlamingoBobTipCatchUp.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"
PS = os.environ.get("BOB_TEST_POWERSHELL") or "powershell.exe"
win = pytest.mark.skipif(os.name != "nt", reason="needs Windows")


def test_fr12364_cmd_wrapper_matches_install_bob_pattern():
    assert INSTALL_CMD.is_file()
    cmd = INSTALL_CMD.read_text(encoding="utf-8")
    assert "Install-BobEarExe.ps1" in cmd
    assert "ExecutionPolicy Bypass" in cmd
    assert "Unblock-File" in cmd
    assert "Install-BobEarExe.cmd" in cmd or "%HERE%" in cmd


def test_fr12364_ps1_documents_restricted_hosts():
    text = INSTALL_PS1.read_text(encoding="utf-8-sig")
    assert "FR #12364" in text
    assert "Restricted" in text or "RemoteSigned" in text
    assert "never Set-ExecutionPolicy" in text


def test_fr12364_common_has_bypass_helper():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "function Invoke-BobiverseBypassFileScript" in text
    assert "FR #12364" in text
    assert "-ExecutionPolicy" in text
    assert "Bypass" in text


def test_fr12364_artifact_installer_uses_bypass_helper():
    text = ARTIFACT.read_text(encoding="utf-8-sig")
    assert "Invoke-BobiverseBypassFileScript" in text
    assert "Install-BobEarExe" in text


def test_fr12364_flamingo_catchup_uses_bypass_helper():
    text = FLAMINGO.read_text(encoding="utf-8-sig")
    assert "Invoke-BobiverseBypassFileScript" in text
    assert "Install-BobEarExe.ps1" in text


def test_fr12364_bob_ear_doc_documents_operator_path():
    doc = EAR_DOC.read_text(encoding="utf-8-sig")
    assert "#12364" in doc
    assert "Install-BobEarExe.cmd" in doc or "Bypass" in doc


@win
def test_fr12364_cmd_forwards_installroot_arg(tmp_path):
    """Proves Install-BobEarExe.cmd runs the ps1 under Bypass (no PSSecurityException)."""
    proc = subprocess.run(
        [
            str(INSTALL_CMD),
            "-InstallRoot",
            str(tmp_path),
            "-SourceExe",
            "C:\\missing\\bob-ear.exe",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        cwd=str(INSTALL_PS1.parent),
    )
    combined = (proc.stdout + proc.stderr).lower()
    assert proc.returncode != 0
    assert "psscurityexception" not in combined
    assert "cannot be loaded because running scripts is disabled" not in combined
    # FR #10601 guard may run before missing-source on fleet boxes with no-update set
    assert "missing source exe" in combined or "install refused" in combined