"""FR #10558: Install-BobEarExe verifies exe hash/size from provenance when present."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
PS = pytest.importorskip("shutil").which("powershell") or "powershell.exe"
WIN = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


def _install_subprocess_env() -> dict[str, str]:
    e = {k: v for k, v in os.environ.items()}
    for k in ("BOBIVERSE_NO_UPDATE", "BOB_AUTOUPDATE"):
        e.pop(k, None)
    return e


def _machine_no_update_guard() -> bool:
    probe = rf"""
. '{COMMON}'
$mach = [Environment]::GetEnvironmentVariable('BOBIVERSE_NO_UPDATE', 'Machine')
if ($mach -and ($mach.Trim() -eq '1')) {{ Write-Output 'YES'; exit 0 }}
Write-Output 'NO'
"""
    p = subprocess.run(
        [PS, "-NoProfile", "-NonInteractive", "-Command", probe],
        capture_output=True,
        text=True,
        timeout=30,
        env=_install_subprocess_env(),
    )
    return p.returncode == 0 and "YES" in p.stdout


def test_fr10558_install_source_pins_exe_hash_gate():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "exe_sha256" in t
    assert "exe_size_bytes" in t
    assert "missing provenance-listed companion" in t
    assert "size mismatch" in t


@WIN
@pytest.mark.skipif(_machine_no_update_guard(), reason="Machine BOBIVERSE_NO_UPDATE=1 blocks Install-BobEarExe")
def test_fr10558_refuses_exe_hash_mismatch(tmp_path):
    root = tmp_path / "bob"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    art = tmp_path / "art"
    art.mkdir()
    good = art / "bob-ear.exe"
    good.write_bytes(b"MZ" + b"x" * 80)
    prov = art / "provenance.txt"
    import hashlib

    h = hashlib.sha256(good.read_bytes()).hexdigest()
    prov.write_text(f"exe_sha256={h}\nexe_size_bytes=99999\n", encoding="ascii")
    r = subprocess.run(
        [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(INSTALL),
            "-InstallRoot",
            str(root),
            "-SourceExe",
            str(good),
            "-ProvenancePath",
            str(prov),
            "-SkipSmoke",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env=_install_subprocess_env(),
    )
    assert r.returncode != 0
    assert "size mismatch" in (r.stdout + r.stderr).lower()