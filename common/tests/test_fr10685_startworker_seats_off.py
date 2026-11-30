"""FR #10685: !startworker refuses when cloud seats-off (same gate as cloud-worker suppressed)."""
from __future__ import annotations

import json
from pathlib import Path

import ear_cloud_workers as ecw
import startworker as sw


def _qdir(tmp_path: Path) -> Path:
    q = tmp_path / "run" / "startworker"
    q.mkdir(parents=True, exist_ok=True)
    return q


def _base_decide(tmp_path: Path, *, env: dict | None = None, write: bool = True):
    qdir = _qdir(tmp_path)
    (qdir / "tray.alive").write_text("1", encoding="utf-8")
    (qdir / "engine.alive").write_text("1", encoding="utf-8")
    gate = sw.StartGate(max_workers=2, cooldown_s=0)
    return sw.decide(
        body="!startworker cursor",
        nick="bob-flamingo",
        account="bob-flamingo",
        channel="#flamingo",
        local_machine="flamingo",
        gate=gate,
        qdir=qdir,
        machine_of_nick=lambda n: "flamingo" if n == "bob-flamingo" else None,
        write=write,
        env=env or {},
    )


def test_startworker_nack_seat_target_zero(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    d = _base_decide(tmp_path, env=env)
    assert d is not None and not d.ok and d.reason == "seats_off"
    assert "seat_target=0" in d.line
    qdir = tmp_path / "run" / "startworker"
    assert not list(qdir.glob("req-*.json"))


def test_startworker_nack_empty_online_disabled(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    flag = _qdir(tmp_path)
    (flag / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    d = _base_decide(tmp_path, env={"BOB_BRIDGE_HOME": str(bridge)})
    assert d is not None and not d.ok and d.reason == "seats_off"
    assert "empty-online.disabled" in d.line


def test_startworker_nack_cloud_disabled(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    d = _base_decide(tmp_path, env={"BOB_CLOUD_DISABLED": "1"})
    assert d is not None and not d.ok and d.reason == "seats_off"
    assert "cloud_disabled" in d.line


def test_startworker_ok_when_seats_on(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    d = _base_decide(tmp_path, env={"BOB_BRIDGE_HOME": str(bridge)}, write=False)
    assert d is not None and d.ok and d.reason == "ok"


def test_startworker_suppressed_does_not_queue_request(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    qdir = _qdir(tmp_path)
    (qdir / "tray.alive").write_text("1", encoding="utf-8")
    (qdir / "engine.alive").write_text("1", encoding="utf-8")
    d = sw.decide(
        body="!startworker agent",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        gate=sw.StartGate(cooldown_s=0),
        qdir=qdir,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        env={"BOB_BRIDGE_HOME": str(bridge)},
        write=True,
    )
    assert d is not None and not d.ok
    assert not any(qdir.glob("req-*.json"))