"""FR #10679: install kill-switches and Start-Bob latch beat stale bridge seat_target."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
START_BOB = (ROOT / "bob" / "scripts" / "Start-Bob.ps1").read_text(encoding="utf-8")
COMMON = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8")
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")


def test_fr10679_read_seat_target_accepts_utf8_bom(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    bom = b"\xef\xbb\xbf" + json.dumps({"seat_target": 0}).encode("utf-8")
    (bridge / "config.json").write_bytes(bom)
    assert ecw._read_seat_target_file(bridge) == 0


def test_fr10679_empty_online_before_positive_seat_target(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    flag = tmp_path / "run" / "startworker"
    flag.mkdir(parents=True)
    (flag / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "empty-online.disabled"
    assert source == "install"


def test_fr10679_fuel_hold_suppresses_despite_seat_target_two(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("hold\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    reason, _src = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "fuel-hold"


def test_fr10679_cloud_seats_disabled_marker(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    (tmp_path / "run").mkdir(parents=True)
    (tmp_path / "run" / "cloud-seats.disabled").write_text("off\n", encoding="utf-8")
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, {})
    assert reason == "cloud-seats.disabled"
    assert source == "install"


def test_fr10761_explicit_bridge_seat_target_zero_beats_stale_nssm_pin(tmp_path: Path, monkeypatch):
    """FR #10761 / #10775: operator BOB_BRIDGE_HOME seat_target=0 suppresses stale NSSM pin."""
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
    assert source == "explicit"


def test_fr10761_stale_bob_cloud_disabled_beats_nssm_pin(tmp_path: Path):
    env = {
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_DISABLED": "1",
    }
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud_disabled"


def test_fr10679_kill_switch_precedence_in_source():
    fn = ECW.split("def cloud_seats_suppressed_detail", 1)[1]
    fn = fn.split("\ndef ", 1)[0]
    body = fn.split('"""', 2)[-1]
    before_pin = body.split("_env_seat_target_pin", 1)[0]
    assert "cloud_seats_disabled" in before_pin
    assert "_env_seat_target_pin" in body


def test_fr10679_start_bob_applies_seats_off_latch():
    assert "Set-BobiverseSeatsOffEarLatch" in START_BOB
    assert "Set-BobiverseSeatsOffEarLatch" in COMMON