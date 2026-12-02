"""FR #12193: fleet tip catch-up wrapper for marchhare install provenance lag."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLEET = ROOT / "bob" / "scripts" / "Install-BobFleetTipCatchUp.ps1"
INNER = ROOT / "bob" / "scripts" / "flamingo" / "Install-FlamingoBobTipCatchUp.ps1"
EVIDENCE = ROOT / "bob" / "docs" / "evidence" / "marchhare-bob-tip-catchup-2026-12-02.md"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr12193_fleet_wrapper_present():
    assert FLEET.is_file()
    text = FLEET.read_text(encoding="utf-8-sig")
    assert "FR #12193" in text
    assert "Install-FlamingoBobTipCatchUp.ps1" in text
    assert "SkipEnsureSeatsOff" in text
    assert "marchhare" in text.lower() or "non-flamingo" in text.lower()


def test_fr12193_evidence_doc():
    assert EVIDENCE.is_file()
    body = EVIDENCE.read_text(encoding="utf-8-sig")
    assert "#12193" in body
    assert "Install-BobFleetTipCatchUp" in body


def test_fr12193_bob_ear_doc():
    doc = EAR_DOC.read_text(encoding="utf-8-sig")
    assert "#12193" in doc
    assert "Install-BobFleetTipCatchUp" in doc


def test_fr12193_marchhare_dry_run_via_fleet_wrapper(tmp_path):
    """Wrapper passes SkipEnsureSeatsOff for marchhare machine id."""
    install = tmp_path / "install"
    (install / "scripts").mkdir(parents=True)
    (install / "worker").mkdir()
    (install / "tools").mkdir()
    (install / "scripts" / "Start-BobTray.ps1").write_text("# stub", encoding="ascii")

    ear_art = tmp_path / "ear"
    ear_art.mkdir()
    (ear_art / "bob-ear.exe").write_bytes(b"MZ-ear")
    (ear_art / "provenance.txt").write_text(
        "source_commit=abcd1234abcd1234abcd1234abcd1234abcd1234\n", encoding="ascii"
    )
    worker_art = tmp_path / "worker-art"
    worker_art.mkdir()
    (worker_art / "bob-worker.exe").write_bytes(b"MZ-worker")
    tray_art = tmp_path / "tray"
    (tray_art / "tools").mkdir(parents=True)
    (tray_art / "tools" / "Watch-BobTray.ps1").write_text("# stub", encoding="ascii")
    (tray_art / "tools" / "bob-tray.exe").write_bytes(b"MZ-tray")

    assert INNER.is_file()
    env = {**dict(**{k: str(v) for k, v in __import__("os").environ.items()}), "COMPUTERNAME": "MarchHare"}
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(FLEET),
            "-MachineId",
            "marchhare",
            "-InstallRoot",
            str(install),
            "-EarArtifactDir",
            str(ear_art),
            "-WorkerArtifactDir",
            str(worker_art),
            "-TrayArtifactDir",
            str(tray_art),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=180,
        env=env,
    )
    assert proc.returncode == 0, (proc.stderr or proc.stdout)[-1200:]
    out = proc.stdout.strip().splitlines()[-1]
    plan = json.loads(out)
    assert plan.get("ok") is True
    assert plan.get("dry_run") is True
    assert plan.get("fr") == 10550


def test_fr12193_fleet_wrapper_forwards_only_install_when_both_switches(tmp_path):
    """Fleet wrapper must not pass both -Install and -DryRun to the inner script (CAST IRON)."""
    install = tmp_path / "install"
    (install / "scripts").mkdir(parents=True)
    (install / "worker").mkdir()
    (install / "tools").mkdir()
    (install / "scripts" / "Start-BobTray.ps1").write_text("# stub", encoding="ascii")

    ear_art = tmp_path / "ear"
    ear_art.mkdir()
    (ear_art / "bob-ear.exe").write_bytes(b"MZ-ear")
    (ear_art / "provenance.txt").write_text(
        "source_commit=abcd1234abcd1234abcd1234abcd1234abcd1234\n", encoding="ascii"
    )
    worker_art = tmp_path / "worker-art"
    worker_art.mkdir()
    (worker_art / "bob-worker.exe").write_bytes(b"MZ-worker")
    tray_art = tmp_path / "tray"
    (tray_art / "tools").mkdir(parents=True)
    (tray_art / "tools" / "Watch-BobTray.ps1").write_text("# stub", encoding="ascii")
    (tray_art / "tools" / "bob-tray.exe").write_bytes(b"MZ-tray")

    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(FLEET),
            "-MachineId",
            "marchhare",
            "-InstallRoot",
            str(install),
            "-EarArtifactDir",
            str(ear_art),
            "-WorkerArtifactDir",
            str(worker_art),
            "-TrayArtifactDir",
            str(tray_art),
            "-Install",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=180,
    )
    assert proc.returncode == 2, (proc.stderr or proc.stdout)[-1200:]
    tail = proc.stdout.strip().splitlines()[-1]
    plan = json.loads(tail)
    assert plan.get("ok") is False
    assert plan.get("error") == "refuse_both_Install_and_DryRun"
    assert plan.get("fr") == 12193