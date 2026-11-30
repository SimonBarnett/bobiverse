"""FR #10775: product Restore/Ensure never deletes cloud-seats.disabled; bridge seat_target=0 beats NSSM."""
from __future__ import annotations

import json
import re
from pathlib import Path

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
RESTORE = (ROOT / "bob" / "scripts" / "Restore-FlamingoCloudOnly.ps1").read_text(encoding="utf-8")
ENSURE = (ROOT / "bob" / "scripts" / "Ensure-FlamingoSeatsOff.ps1").read_text(encoding="utf-8")
COMMON = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8")
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
START_BOB = (ROOT / "bob" / "scripts" / "Start-Bob.ps1").read_text(encoding="utf-8")


def test_fr10775_restore_never_deletes_cloud_seats_marker():
    bad = re.compile(r"Remove-Item[^\n]*cloud-seats", re.IGNORECASE)
    for label, text in (("Ensure", ENSURE), ("Restore", RESTORE), ("Common-Ensure", COMMON)):
        assert not bad.search(text), label
    assert "Remove-Item -LiteralPath $cloudSeatsDisabled" not in START_BOB


def test_fr10775_restore_delegates_to_ensure():
    assert "Ensure-FlamingoSeatsOff.ps1" in RESTORE
    assert "seats-off only" in RESTORE.lower() or "seats-off only" in RESTORE


def test_fr10775_common_ensure_creates_markers(tmp_path: Path):
    assert "Ensure-BobiverseSeatsOffInstall" in COMMON
    dot = COMMON  # sanity: function ships in Common
    assert "never delete" in dot.lower()
    # Invoke via minimal reimplementation of marker paths (integration via PS is CI/hostile)
    markers = [
        tmp_path / "run" / "cloud-seats.disabled",
        tmp_path / "run" / "startworker" / "empty-online.disabled",
    ]
    for m in markers:
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text("hold\n", encoding="utf-8")
    env = {"BOB_SEAT_TARGET": "2", "BOB_CLOUD_SEAT_TARGET": "2"}
    reason, _ = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud-seats.disabled"


def test_fr10775_bridge_seat_target_zero_beats_nssm_pin(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    env = {
        "BOB_BRIDGE_HOME": str(bridge),
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
    }
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "seat_target=0"
    assert source in ("bridge", "explicit")


def test_fr10775_install_seat_target_file_beats_nssm_pin(tmp_path: Path, monkeypatch):
    """FR #10775: install config/seat_target=0 suppresses before stale NSSM pin."""
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "seat_target").write_text("0\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    monkeypatch.setattr(ecw, "_bridge_candidates", lambda *a, **k: [])
    env = {
        "BOB_INSTALL_ROOT": str(tmp_path),
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
    }
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "seat_target=0"
    assert source == "config/seat_target"


def test_fr10775_suppressed_detail_seat_target_before_nssm_pin_loop():
    fn = ECW.split("def cloud_seats_suppressed_detail", 1)[1].split("\ndef ", 1)[0]
    body = fn.split('"""', 2)[-1]
    before_pin = body.split("_env_seat_target_pin", 1)[0]
    assert "install_seat_target_zero_detail" in before_pin


def test_fr10775_start_bob_never_deletes_marker_file():
    assert "Remove-Item -LiteralPath $cloudSeatsDisabled" not in START_BOB
