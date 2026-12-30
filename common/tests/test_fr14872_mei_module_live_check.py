"""FR #14872: _MEI reclaim must treat loaded module paths as live, not CommandLine only."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SEAT = ROOT / "common" / "scripts" / "Clear-BobiverseSeatDisk.ps1"


def test_fr14872_mei_live_check_includes_module_file_names():
    text = SEAT.read_text(encoding="utf-8")
    assert "FR #14872" in text
    assert "function Get-Win32ProcessModuleFileNames" in text
    assert "Win32_ProcessModule" in text
    assert "function Test-LiveModuleUnderMeiExtract" in text
    test_mei = text.split("function Test-MeiPathCitedByLiveProcess", 1)[1].split("function Remove-AgedMeiExtractDirs", 1)[0]
    assert "ModuleFileNames" in test_mei
    assert "Test-LiveModuleUnderMeiExtract" in test_mei
    mei = text.split("function Remove-AgedMeiExtractDirs", 1)[1].split("function Remove-AgedPtPytestLeftovers", 1)[0]
    assert "Get-Win32ProcessModuleFileNames" in mei
    assert mei.count("Get-CimInstance") == 0


def test_fr14861_header_mentions_module_prefix_not_commandline_only():
    text = SEAT.read_text(encoding="utf-8")
    header = text.split(".EXAMPLE", 1)[0]
    assert "module FileName" in header or "loaded module" in header
    assert "CommandLine only" not in header


def test_fr14872_module_prefix_helper_ordinal_ignore_case():
    text = SEAT.read_text(encoding="utf-8")
    block = text.split("function Test-LiveModuleUnderMeiExtract", 1)[1].split("function Test-MeiPathCitedByLiveProcess", 1)[0]
    assert "OrdinalIgnoreCase" in block
    assert r"TrimEnd('\', '/')" in block or "TrimEnd" in block