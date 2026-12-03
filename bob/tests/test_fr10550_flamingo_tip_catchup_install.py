"""FR #10550: flamingo bob-ear/tray/worker tip catch-up from green CI artifacts."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSTALL = ROOT / "bob" / "scripts" / "flamingo" / "Install-FlamingoBobTipCatchUp.ps1"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr10550_install_script_present():
    assert INSTALL.is_file()


def test_fr10550_install_script_pins():
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #10550" in text
    assert "build-bob-ear.yml" in text
    assert "build-bob-worker.yml" in text
    assert "build-bob-tray.yml" in text
    assert "Install-BobEarExe.ps1" in text
    assert "Invoke-BobiverseBypassFileScript" in text
    assert "Install-BobWorkerHotpatch.ps1" in text
    assert "Install-BobTrayHotpatch.ps1" in text
    assert "Ensure-FlamingoSeatsOff.ps1" in text
    assert "Restart-Service ircBob" in text
    assert "Write-BobTrayDeployedIdentity.ps1" in text
    assert "dry_run" in text.lower() or "DryRun" in text
    for bad in ("BobIrcd", "ircd.yaml", "Ergo"):
        assert bad not in text or "never" in text.lower()


def test_fr10550_bob_ear_doc_mentions_catchup():
    doc = EAR_DOC.read_text(encoding="utf-8-sig")
    assert "#10550" in doc
    assert "Install-FlamingoBobTipCatchUp" in doc


def test_fr10550_dry_run_json_ok(tmp_path):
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
    (worker_art / "provenance.txt").write_text(
        "exe_sha256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n",
        encoding="ascii",
    )
    tray_art = tmp_path / "tray"
    (tray_art / "tools").mkdir(parents=True)
    (tray_art / "src" / "Public").mkdir(parents=True)
    (tray_art / "tools" / "Watch-BobTray.ps1").write_text("# stub", encoding="ascii")
    (tray_art / "src" / "Public" / "Get-BobTrayHover.ps1").write_text("# stub", encoding="ascii")
    (tray_art / "tools" / "bob-tray.exe").write_bytes(b"MZ-tray")

    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(INSTALL),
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
        timeout=120,
    )
    assert proc.returncode == 0, (proc.stderr or proc.stdout)[-800:]
    out = proc.stdout.strip().splitlines()[-1]
    plan = json.loads(out)
    assert plan.get("ok") is True
    assert plan.get("dry_run") is True
    assert plan.get("fr") == 10550
    assert plan.get("install_root") == str(install).replace("/", "\\")
    order = plan.get("order") or []
    assert order[:3] == ["worker", "tray", "ear"]


def test_fr10550_refuses_install_and_dryrun_together():
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-File",
            str(INSTALL),
            "-Install",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert proc.returncode == 2
    assert "refuse_both_Install_and_DryRun" in proc.stdout