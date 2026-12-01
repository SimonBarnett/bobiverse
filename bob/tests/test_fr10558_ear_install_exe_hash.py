"""FR #10558: Install-BobEarExe verifies exe hash/size from provenance when present."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from repo_layout import ROOT

INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
PS = pytest.importorskip("shutil").which("powershell") or "powershell.exe"
WIN = pytest.mark.skipif(__import__("sys").platform != "win32", reason="needs Windows")


def test_fr10558_install_source_pins_exe_hash_gate():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #10558" in t
    assert "exe_sha256" in t
    assert "exe_size_bytes" in t
    assert "missing provenance-listed companion" in t


@WIN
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
    )
    assert r.returncode != 0
    assert "size mismatch" in (r.stdout + r.stderr).lower()