"""MRB #13820: hostile pin — hotpatch publish asserts dll version resources."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"


def test_mrb13820_hotpatch_publish_sets_file_version_and_asserts_dll():
    text = BUILD.read_text(encoding="utf-8")
    hotpatch = text.split("if ($ExistingEarExe)", 1)[1].split("if ($Version -ne '4.0.0'", 1)[0]
    assert "-p:FileVersion=" in hotpatch
    assert "Assert-BobEarHostDllVersion" in hotpatch
    assert "hotpatch stage already exists" in hotpatch
    assert "cannot be combined with -Version" in hotpatch