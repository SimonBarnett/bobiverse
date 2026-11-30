"""Flamingo cloud-only: NSSM pin keeps cloud with empty-online; kill-switch still wins."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_fr10726_kill_switch_beats_nssm_env_pin(tmp_path: Path):
    (tmp_path / "run").mkdir(parents=True)
    (tmp_path / "run" / "cloud-seats.disabled").write_text("kill\n", encoding="utf-8")
    env = {
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
        "BOB_INSTALL_ROOT": str(tmp_path),
    }
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud-seats.disabled"
    assert source == "install"
    assert ecw.read_bridge_seat_target(env) == 2


def test_cloud_disabled_marker_beats_nssm_pin_and_empty_online(tmp_path: Path):
    (tmp_path / "run" / "startworker").mkdir(parents=True)
    (tmp_path / "run" / "startworker" / "empty-online.disabled").write_text("CLOUD ONLY\n", encoding="utf-8")
    (tmp_path / "run" / "cloud-seats.disabled").write_text("kill\n", encoding="utf-8")
    env = {
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
        "BOB_INSTALL_ROOT": str(tmp_path),
    }
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud-seats.disabled"
    assert source == "install"
    assert ecw.read_bridge_seat_target(env) == 2


def test_env_pin_keeps_cloud_with_empty_online_desktop_block(tmp_path: Path):
    (tmp_path / "run" / "startworker").mkdir(parents=True)
    (tmp_path / "run" / "startworker" / "empty-online.disabled").write_text("CLOUD ONLY\n", encoding="utf-8")
    env = {
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
        "BOB_INSTALL_ROOT": str(tmp_path),
    }
    assert ecw.cloud_seats_suppressed(tmp_path, env) == ""
    assert ecw.read_bridge_seat_target(env) == 2


def test_empty_online_alone_does_not_suppress(tmp_path: Path, monkeypatch):
    (tmp_path / "run" / "startworker").mkdir(parents=True)
    (tmp_path / "run" / "startworker" / "empty-online.disabled").write_text("CLOUD ONLY\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda env=None, registry=None: (False, ""))
    monkeypatch.setattr(ecw, "_bridge_candidates", lambda env=None: [])
    env = {
        "BOB_INSTALL_ROOT": str(tmp_path),
        "BOB_SEAT_TARGET": "2",
        "BOB_CLOUD_SEAT_TARGET": "2",
    }
    assert ecw.cloud_seats_suppressed(tmp_path, env) == ""


def test_seat_finish_line_strips_markdown():
    line = ecw.seat_finish_line(
        ["**DONE FR SimonBarnett/bobiverse#10678 https://github.com/SimonBarnett/bobiverse/pull/1**"],
        "FR",
        "SimonBarnett/bobiverse",
        "10678",
    )
    assert line.startswith("DONE FR SimonBarnett/bobiverse#10678")