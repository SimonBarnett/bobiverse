"""FR #10668: ear cloud suppress honours BOB_CLOUD_DISABLED, BOM seat_target, empty-online."""
from __future__ import annotations

import json
from pathlib import Path

import ear_cloud_workers as ecw


def test_fr10662_bridge_seat_target_reads_utf8_bom(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    payload = json.dumps({"seat_target": 0}).encode("utf-8-sig")
    (bridge / "config.json").write_bytes(payload)
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    assert ecw.read_bridge_seat_target(env) == 0
    assert ecw.cloud_seats_suppressed(tmp_path, env) == "seat_target=0"


def test_fr10659_bob_cloud_disabled_suppresses(tmp_path, monkeypatch):
    def _resolve(env=None, **kwargs):
        e = env if env is not None else {}
        raw = str(e.get("BOB_CLOUD_DISABLED") or "").strip().lower()
        if raw in ("1", "true", "yes", "on"):
            return True, "process"
        return False, ""

    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", _resolve)
    env = {"BOB_CLOUD_DISABLED": "1"}
    assert ecw.cloud_seats_suppressed(tmp_path, env) == "cloud_disabled"
    assert ecw.cloud_seats_suppressed(tmp_path, {"BOB_CLOUD_DISABLED": "0"}) == ""
    assert ecw.cloud_seats_suppressed(tmp_path, {}) == ""


def test_fr10668_empty_online_disabled_suppresses_ear_cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    flag = tmp_path / "run" / "startworker"
    flag.mkdir(parents=True)
    (flag / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    assert ecw.cloud_seats_suppressed(tmp_path, {}) == "empty-online.disabled"


def test_fr10668_seat_target_preempts_empty_online(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    flag = tmp_path / "run" / "startworker"
    flag.mkdir(parents=True)
    (flag / "empty-online.disabled").write_text("", encoding="utf-8")
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    assert ecw.cloud_seats_suppressed(tmp_path, env) == "seat_target=0"