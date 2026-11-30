"""FR #10775: durable flamingo seats-off hotpatch never deletes cloud-seats.disabled."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLAMINGO = ROOT / "bob" / "scripts" / "flamingo"


def _ps1_text(name: str) -> str:
    return (FLAMINGO / name).read_text(encoding="utf-8")


def test_fr10775_repo_scripts_never_delete_cloud_seats_disabled():
    import re

    rm_cloud = re.compile(r"(?is)Remove-Item\b[^\n\r]*cloud-seats\.disabled")
    pin2 = re.compile(r"seat_target\s*=\s*2")
    for leaf in (
        "Ensure-FlamingoSeatsOff.ps1",
        "Restore-FlamingoSeatsOff.ps1",
        "Restore-FlamingoCloudOnly.ps1",
        "Watch-FlamingoCloudSeats.ps1",
    ):
        text = _ps1_text(leaf)
        assert not rm_cloud.search(text), leaf
        assert not pin2.search(text), leaf
        assert "cloud-only pin beats kill-switch" not in text


def test_fr10775_assert_passes_on_repo_bundle():
    script = FLAMINGO / "Assert-FlamingoSeatsOffHotpatch.ps1"
    r = subprocess.run(
        ["powershell", "-NoProfile", "-File", str(script), "-HotpatchDir", str(FLAMINGO)],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )
    assert r.returncode == 0, r.stderr or r.stdout
    assert "False" not in (r.stdout or "").split("Errors", 1)[0]


def test_fr10775_assert_fails_on_inverted_script(tmp_path: Path):
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "evil.ps1").write_text(
        "Remove-Item -LiteralPath run\\cloud-seats.disabled\n",
        encoding="utf-8",
    )
    script = FLAMINGO / "Assert-FlamingoSeatsOffHotpatch.ps1"
    r = subprocess.run(
        ["powershell", "-NoProfile", "-File", str(script), "-HotpatchDir", str(bad_dir)],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )
    assert r.returncode == 1, r.stdout


def test_fr10775_ensure_creates_markers_idempotent(tmp_path: Path):
    ensure = FLAMINGO / "Ensure-FlamingoSeatsOff.ps1"
    r1 = subprocess.run(
        ["powershell", "-NoProfile", "-File", str(ensure), "-InstallRoot", str(tmp_path), "-Quiet"],
        capture_output=True,
        text=True,
        timeout=180,
        cwd=str(ROOT),
    )
    assert r1.returncode == 0, r1.stderr or r1.stdout
    marker = tmp_path / "run" / "cloud-seats.disabled"
    assert marker.is_file()
    first = marker.read_text(encoding="utf-8")

    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")

    r2 = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            f"$env:BOB_BRIDGE_HOME='{bridge}'; & '{ensure}' -InstallRoot '{tmp_path}' -Quiet",
        ],
        capture_output=True,
        text=True,
        timeout=180,
        cwd=str(ROOT),
    )
    assert r2.returncode == 0, r2.stderr or r2.stdout
    assert marker.read_text(encoding="utf-8") == first
    cfg = json.loads((bridge / "config.json").read_text(encoding="utf-8"))
    assert cfg["seat_target"] == 0


def test_fr10775_restore_compat_forwards_without_invert():
    text = _ps1_text("Restore-FlamingoCloudOnly.ps1")
    assert "Restore-FlamingoSeatsOff.ps1" in text
    assert "Remove-Item" not in text


def test_fr10775_install_stages_bundle_under_hotpatch(tmp_path: Path):
    install = FLAMINGO / "Install-FlamingoSeatsOffHotpatch.ps1"
    r = subprocess.run(
        ["powershell", "-NoProfile", "-File", str(install), "-InstallRoot", str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=180,
        cwd=str(ROOT),
    )
    assert r.returncode == 0, r.stderr or r.stdout
    dest = tmp_path / "home" / "hotpatch" / "flamingo-seats-off"
    for leaf in (
        "Ensure-FlamingoSeatsOff.ps1",
        "Restore-FlamingoSeatsOff.ps1",
        "Restore-FlamingoCloudOnly.ps1",
        "Watch-FlamingoCloudSeats.ps1",
        "Assert-FlamingoSeatsOffHotpatch.ps1",
    ):
        assert (dest / leaf).is_file(), leaf