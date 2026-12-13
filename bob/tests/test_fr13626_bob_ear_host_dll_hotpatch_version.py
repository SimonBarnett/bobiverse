"""FR #13626: host dll hotpatch inherits bob-ear.exe product version."""
from __future__ import annotations

from pathlib import Path

import pytest

from bob_ear_host_version import msbuild_file_version, normalize_exe_product_version

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_normalize_exe_product_version_strips_plus_metadata():
    assert normalize_exe_product_version("4.0.0+6e4ed77c") == "4.0.0"
    assert normalize_exe_product_version("  4.2.7-rc.1+fixture  ") == "4.2.7-rc.1"


def test_msbuild_file_version_numeric_triplet():
    assert msbuild_file_version("4.0.0") == "4.0.0.0"
    assert msbuild_file_version("4.2.7-rc.1") == "4.2.7.0"


def test_msbuild_file_version_rejects_invalid():
    with pytest.raises(ValueError):
        msbuild_file_version("")
    with pytest.raises(ValueError):
        msbuild_file_version("not-a-version")


def test_build_bob_ear_net_hotpatch_mode_pins():
    text = _t(BUILD)
    assert "ExistingEarExe" in text
    assert "ear-net-hotpatch" in text
    assert "IncludeSourceRevisionInInformationalVersion=false" in text
    assert "bob-ear.dll" in text
    assert "bob-ear.deps.json" in text
    assert "bob-ear.runtimeconfig.json" in text
    assert "GetVersionInfo" in text or "FileVersionInfo" in text