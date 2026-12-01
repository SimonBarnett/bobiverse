"""FR #11021: PyInstaller onefile breaks native OWN_PROCESS SCM (Event 7039).

SCM must launch and RUNNING-report from the same PID. Onefile re-execs to a child;
StartServiceCtrlDispatcher in the child leaves the service START_PENDING forever.
"""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

BUILD = ROOT / "airc" / "scripts" / "Build-Airc.ps1"
PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
OPS = ROOT / "airc" / "docs" / "airc-ops.md"
SCM_HOST = ROOT / "airc" / "scripts" / "airc_scm_host.py"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr11021_build_uses_onedir_not_onefile():
    text = _read(BUILD)
    assert "11021" in text or "7039" in text or "OWN_PROCESS" in text
    assert "--onedir" in text
    assert "--onefile" not in text


def test_fr11021_pack_stages_onedir_folder():
    text = _read(PACK)
    assert "11021" in text or "onedir" in text.lower()
    assert "Get-ChildItem" in text
    assert "onedirRoot" in text or "onedir" in text.lower()


def test_fr11021_ops_documents_onedir_scm():
    text = _read(OPS)
    assert "11021" in text or "7039" in text or "onedir" in text.lower()
    assert "onefile" in text.lower() or "one-file" in text.lower()


def test_fr11021_scm_host_module_present():
    assert "StartServiceCtrlDispatcher" in _read(SCM_HOST)


def test_fr11021_build_airc_workflow_stages_onedir_tree():
    wf = ROOT / ".github" / "workflows" / "build-airc.yml"
    text = _read(wf)
    assert "11021" in text or "onedir" in text.lower()
    assert "Get-ChildItem" in text
    assert "onedirRoot" in text or "Split-Path -Parent $exe" in text
    assert "missing airc.exe (onedir FR #11021)" in text