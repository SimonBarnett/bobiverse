"""FR #10670: ear cloud seats honour seats-off markers and recheck at runtime."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

import ear_cloud_workers as ecw


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1", True),
        ("true", True),
        (" yes ", True),
        ("0", False),
        ("", False),
        ("false", False),
    ],
)
def test_cloud_disabled_truthy(value, expected):
    assert ecw._cloud_disabled_truthy(value) is expected


def test_resolve_bob_cloud_disabled_process():
    assert ecw.resolve_bob_cloud_disabled({"BOB_CLOUD_DISABLED": "1"}) == (True, "process")


def test_cloud_seats_precedence_cloud_disabled_over_seat_target(tmp_path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    env = {"BOB_BRIDGE_HOME": str(bridge), "BOB_CLOUD_DISABLED": "1"}
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud_disabled"
    assert source == "process"


def test_empty_online_disabled_suppresses_ear_cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    flag = tmp_path / "run" / "startworker"
    flag.mkdir(parents=True)
    (flag / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    env = {"BOB_BRIDGE_HOME": str(bridge)}
    reason, _src = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "empty-online.disabled"


def test_explicit_bridge_hides_user_bridge_seat_target(tmp_path):
    explicit = tmp_path / "explicit"
    explicit.mkdir()
    (explicit / "config.json").write_text(json.dumps({"seat_target": 2}), encoding="utf-8")
    user = tmp_path / "userhome" / ".grok" / "bob-bridge"
    user.mkdir(parents=True)
    (user / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")

    def fake_profiles(_registry=None):
        return [("S-1-5-21-9", tmp_path / "userhome")]

    env = {"BOB_BRIDGE_HOME": str(explicit)}
    with mock.patch.object(ecw, "_iter_loaded_user_profiles", fake_profiles):
        assert ecw.cloud_seats_suppressed_detail(tmp_path, env) == ("", "")


def test_user_bridge_seat_target_zero_when_no_explicit(tmp_path, monkeypatch):
    bridge = tmp_path / "uprofile" / ".grok" / "bob-bridge"
    bridge.mkdir(parents=True)
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")

    def fake_profiles(_registry=None):
        return [("S-1-5-21-7", tmp_path / "uprofile")]

    monkeypatch.setattr(ecw, "_iter_loaded_user_profiles", fake_profiles)

    import repo_clone_store

    monkeypatch.setattr(repo_clone_store, "bridge_home", lambda _e=None: "")
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, {})
    assert reason == "seat_target=0"
    assert source == "user:S-1-5-21-7"


def test_start_from_ear_logs_before_task_disable(tmp_path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    order: list[str] = []

    def _disable(machine, log):
        order.append("disable")
        return []

    monkeypatch.setattr(ecw, "disable_cloud_scheduled_tasks", _disable)
    monkeypatch.setattr(ecw, "run_pair", lambda **_kw: order.append("pair"))

    ear = mock.MagicMock()
    ear._cloud_workers_started = False
    ear.args = mock.MagicMock(nick="bob-flamingo", host="127.0.0.1", port=6697, password="")
    ear.original_nick = "bob-flamingo"
    ear._shop_channel.return_value = "#flamingo"
    ear._install_root.return_value = tmp_path
    logged: list[str] = []

    import irc_agent

    with mock.patch.object(irc_agent, "info", side_effect=lambda m: logged.append(m)):
        with mock.patch.dict("os.environ", {"BOB_BRIDGE_HOME": str(bridge)}, clear=False):
            ecw.start_from_ear(ear)
    assert "pair" not in order
    assert order == ["disable"]  # task cleanup on suppress when BOB_CLOUD_USER unset (FR #10601)
    assert any("suppressed" in line and "flamingo-cloud1" in line for line in logged)
    assert any("source=" in line for line in logged)


def test_disable_cloud_scheduled_tasks_timeout_continues(monkeypatch):
    import subprocess

    calls = {"n": 0}
    lines: list[str] = []

    def _run(*_a, **_k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise subprocess.TimeoutExpired(cmd="schtasks", timeout=30)
        return mock.Mock(returncode=0)

    monkeypatch.setattr(ecw.subprocess, "run", _run)
    ecw.disable_cloud_scheduled_tasks(
        "flamingo",
        log=lines.append,
    )
    assert calls["n"] >= 2