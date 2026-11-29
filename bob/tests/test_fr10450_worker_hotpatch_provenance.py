"""FR #10450: worker hotpatch must copy provenance.txt with bob-worker.exe."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOTPATCH = ROOT / "bob" / "scripts" / "Install-BobWorkerHotpatch.ps1"
FLEET = ROOT / "common" / "scripts" / "Update-BobFleet.ps1"


def test_fr10450_install_script_present():
    assert HOTPATCH.is_file()


def test_fr10450_install_script_copy_pins():
    text = HOTPATCH.read_text(encoding="utf-8-sig")
    assert "provenance.txt" in text
    assert "bob-worker.exe.sha256" in text
    assert "ROLLBACK.ps1" in text
    assert "FR #10450" in text
    assert "exe_sha256" in text


def test_fr10450_updatefleet_remote_copies_provenance():
    text = FLEET.read_text(encoding="utf-8-sig")
    assert "Install-UpdateFleetWorkerRemote" in text
    remote = text.split("function Install-UpdateFleetWorkerRemote", 1)[1].split(
        "function ", 1
    )[0]
    assert "provenance.txt" in remote
    assert "provenance exe_sha256 mismatch" in remote


def test_fr10450_hotpatch_install_updates_provenance(tmp_path):
    """Dry install into temp: provenance exe_sha256 matches installed exe."""
    install = tmp_path / "install"
    worker = install / "worker"
    worker.mkdir(parents=True)
    old = worker / "bob-worker.exe"
    old.write_bytes(b"MZ-old-worker")
    old_hash = hashlib.sha256(old.read_bytes()).hexdigest()
    (worker / "provenance.txt").write_text(
        f"source_commit=deadbeef\nexe_sha256={old_hash}\n", encoding="ascii"
    )

    art = tmp_path / "art"
    art.mkdir()
    new = art / "bob-worker.exe"
    new.write_bytes(b"MZ-new-worker-build")
    new_hash = hashlib.sha256(new.read_bytes()).hexdigest()
    (art / "bob-worker.exe.sha256").write_text(
        f"{new_hash}  bob-worker.exe\n", encoding="ascii"
    )
    (art / "provenance.txt").write_text(
        f"source_commit=8dbdea9a\nexe_sha256={new_hash}\n", encoding="ascii"
    )

    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(HOTPATCH),
            "-InstallRoot",
            str(install),
            "-ArtifactDir",
            str(art),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )
    assert proc.returncode == 0, (proc.stderr or proc.stdout)[-500:]
    live_hash = hashlib.sha256((worker / "bob-worker.exe").read_bytes()).hexdigest()
    assert live_hash == new_hash
    prov = (worker / "provenance.txt").read_text(encoding="ascii")
    assert new_hash in prov
    assert "8dbdea9a" in prov
    rb = list(install.glob("_hotpatch_*-worker-*/ROLLBACK.ps1"))
    assert rb, "expected backup ROLLBACK.ps1"


def test_fr10450_hotpatch_refuses_missing_artifact_provenance(tmp_path):
    """MRB #10479: refuse swap when artifact has no provenance.txt (FR #10450)."""
    install = tmp_path / "install"
    worker = install / "worker"
    worker.mkdir(parents=True)
    (worker / "bob-worker.exe").write_bytes(b"MZ-old")
    art = tmp_path / "art"
    art.mkdir()
    exe = art / "bob-worker.exe"
    exe.write_bytes(b"MZ-new")
    h = hashlib.sha256(exe.read_bytes()).hexdigest()
    (art / "bob-worker.exe.sha256").write_text(f"{h}  bob-worker.exe\n", encoding="ascii")
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(HOTPATCH),
            "-InstallRoot",
            str(install),
            "-ArtifactDir",
            str(art),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )
    assert proc.returncode != 0
    assert "artifact missing provenance.txt" in (proc.stderr or proc.stdout)
    assert (worker / "bob-worker.exe").read_bytes() == b"MZ-old"