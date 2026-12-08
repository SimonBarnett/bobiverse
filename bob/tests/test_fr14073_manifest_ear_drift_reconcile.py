"""FR #14073: install_manifest_ear_drift receipts reconcile via Sync-BobInstallRootIdentityFromEar."""
from __future__ import annotations

import json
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


def test_fr14073_fingerprint_shape(identity_mod):
    assert identity_mod.fingerprint_manifest_ear_drift("redqueen") == (
        "install_manifest_ear_drift:redqueen"
    )


def test_fr14073_sync_script_shipped():
    assert (SCRIPTS / "Sync-BobInstallRootIdentityFromEar.ps1").is_file()
    assert (SCRIPTS / "Write-BobInstallRootIdentity.ps1").is_file()


def test_fr14073_reconcile_clears_drift(tmp_path: Path, identity_mod):
    ear = "d5b2f53df8badcb1a5cebf0bddcca7f08d91cab8"
    stale = "054ca2ac227086715186b0bb8336e8fb2f525f0c"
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
    assert identity_mod.manifest_ear_drift(tmp_path)["drift"] is True

    writer = SCRIPTS / "Write-BobInstallRootIdentity.ps1"
    import shutil
    import subprocess

    ps = shutil.which("powershell.exe") or shutil.which("powershell")
    if not ps:
        pytest.skip("PowerShell required")
    subprocess.run(
        [
            ps,
            "-NoProfile",
            "-File",
            str(writer),
            "-InstallRoot",
            str(tmp_path),
            "-Commit",
            ear,
            "-Builder",
            "test_fr14073",
            "-Fr",
            "14073",
        ],
        check=True,
    )
    assert identity_mod.manifest_ear_drift(tmp_path)["drift"] is False