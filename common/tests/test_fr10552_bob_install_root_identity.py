"""FR #10552: install-root MANIFEST tracks scripts\\provenance.txt (ear)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from repo_layout import REPO

SCRIPTS = REPO / "bob" / "scripts"
COMMON = REPO / "common" / "scripts"


@pytest.fixture(scope="module")
def identity_mod():
    import sys

    sys.path.insert(0, str(COMMON))
    import bob_install_root_identity as m  # noqa: WPS433

    return m


def test_fr10552_manifest_ear_drift_detected(tmp_path: Path, identity_mod):
    ear = "b440803bdeadbeef00000000000000000000000"
    stale = "531ceb2212345678901234567890123456789ab"
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "provenance.txt").write_text(
        f"source_commit={ear}\n", encoding="ascii"
    )
    (tmp_path / "MANIFEST.json").write_text(
        json.dumps({"source_commit": stale}) + "\n", encoding="utf-8"
    )
    (tmp_path / "provenance.txt").write_text(
        f"source_commit={stale}\n", encoding="ascii"
    )
    doc = identity_mod.manifest_ear_drift(tmp_path)
    assert doc["drift"] is True
    assert "manifest_vs_ear" in doc["reasons"]


def test_fr10552_manifest_ear_aligned(tmp_path: Path, identity_mod):
    sha = "b440803bdeadbeef00000000000000000000000"
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "provenance.txt").write_text(
        f"source_commit={sha}\n", encoding="ascii"
    )
    (tmp_path / "MANIFEST.json").write_text(
        json.dumps({"source_commit": sha}) + "\n", encoding="utf-8"
    )
    (tmp_path / "provenance.txt").write_text(
        f"source_commit={sha}\n", encoding="ascii"
    )
    assert identity_mod.manifest_ear_drift(tmp_path)["drift"] is False


PS = shutil.which("powershell.exe") or shutil.which("powershell") or shutil.which("pwsh")


@pytest.mark.skipif(not PS, reason="PowerShell required")
def test_fr10552_write_install_root_identity_atomic(tmp_path: Path):
    writer = SCRIPTS / "Write-BobInstallRootIdentity.ps1"
    sha = "da336cacb1559f5d23cfc7751bfbaa5b517c6695"
    subprocess.run(
        [
            PS,
            "-NoProfile",
            "-File",
            str(writer),
            "-InstallRoot",
            str(tmp_path),
            "-Commit",
            sha,
            "-Builder",
            "test_fr10552",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    man = json.loads((tmp_path / "MANIFEST.json").read_text(encoding="utf-8"))
    prov = (tmp_path / "provenance.txt").read_text(encoding="utf-8")
    assert man["source_commit"] == sha.lower()
    assert f"source_commit={sha.lower()}" in prov
    assert not (tmp_path / "tools" / "MANIFEST.json").exists()


def test_fr10552_install_ear_exe_wires_sync():
    text = (SCRIPTS / "Install-BobEarExe.ps1").read_text(encoding="utf-8-sig")
    sync = (SCRIPTS / "Sync-BobInstallRootIdentityFromEar.ps1").read_text(encoding="utf-8-sig")
    assert "Sync-BobInstallRootIdentityFromEar" in text
    assert "Write-BobInstallRootIdentity" in sync


def test_fr10552_worker_and_tray_hotpatch_wire_sync():
    worker = (SCRIPTS / "Install-BobWorkerHotpatch.ps1").read_text(encoding="utf-8-sig")
    tray = (SCRIPTS / "Install-BobTrayHotpatch.ps1").read_text(encoding="utf-8-sig")
    assert "Sync-BobInstallRootIdentityFromEar" in worker
    assert "Sync-BobInstallRootIdentityFromEar" in tray