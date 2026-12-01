"""FR #10556: Build-BobEar Start-Process argv + Install-BobEarExe --help smoke exit quirks."""
from __future__ import annotations

import re

from repo_layout import ROOT

BUILD = ROOT / "bob" / "scripts" / "Build-BobEar.ps1"
INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr10556_build_bob_ear_pyinstaller_argv_array():
    text = BUILD.read_text(encoding="utf-8-sig")
    assert "FR #10556" in text
    assert "Start-Process -FilePath $Python -ArgumentList $argList" in text
    assert "ArgumentList $argText" not in text
    assert "Test-BobiverseBobEarHelpSmoke" in text


def test_fr10556_install_bob_ear_help_smoke_helper():
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #10556" in text
    assert "Test-BobiverseBobEarHelpSmoke" in text
    assert "-SkipSmoke" in text


def test_fr10556_common_help_smoke_accepts_ps_native_exit_quirks():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "function Test-BobiverseBobEarHelpSmoke" in text
    assert "10556" in text
    assert re.search(r"\$ExitCode\s+-in\s+0,\s*-1,\s*2", text)


def test_fr10556_bob_ear_doc_mentions_smoke_quirks():
    doc = DOC.read_text(encoding="utf-8")
    assert "FR #10556" in doc
    assert "Test-BobiverseBobEarHelpSmoke" in doc
    assert "-SkipSmoke" in doc