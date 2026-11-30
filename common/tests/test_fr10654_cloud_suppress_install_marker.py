"""FR #10654 / #10655: install seat_target=0 markers + digest purge when cloud suppressed."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import bobreport
import ear_cloud_workers as ecw


def test_fr10654_run_seat_target_marker_beats_nssm_pin(tmp_path: Path, monkeypatch):
    (tmp_path / "run").mkdir(parents=True)
    (tmp_path / "run" / "seat_target.0").write_text("seats-off\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    monkeypatch.setattr(ecw, "_bridge_candidates", lambda *a, **k: [])
    env = {"BOB_CLOUD_SEAT_TARGET": "2", "BOB_SEAT_TARGET": "2"}
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "seat_target=0"
    assert source == "run/seat_target.0"


def test_fr10654_publish_cloud_suppress_digest_removes_cloud_workers(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOB_DIGEST_HOME", raising=False)
    monkeypatch.setattr(bobreport, "roster_machine_ids", lambda *a, **k: ("flamingo",))
    monkeypatch.setattr(bobreport, "is_roster_machine", lambda *a, **k: True)
    mid = "flamingo"
    doc = bobreport.empty_digest()
    doc["machines"][mid] = {
        "online": True,
        "worker_list": [
            {"nick": "flamingo-cloud1", "state": "idle"},
            {"nick": "flamingo-cloud2", "state": "idle"},
        ],
        "workers": {},
        "seat_target": 2,
    }
    bobreport.save_digest(tmp_path, doc)
    ear = mock.MagicMock()
    ear.home = tmp_path
    ear.live_nick = "bob-flamingo"
    logged: list[str] = []
    ecw.publish_cloud_suppress_digest(
        ear,
        mid,
        tmp_path,
        "seat_target=0",
        log=logged.append,
    )
    out = bobreport.load_digest(tmp_path)
    ent = out["machines"][mid]
    assert ent.get("seat_target") == 0
    assert ent.get("worker_list") == []
    assert any("digest-suppress" in line for line in logged)


def test_fr10654_start_from_ear_purges_digest_on_suppress(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOB_DIGEST_HOME", raising=False)
    monkeypatch.setattr(bobreport, "roster_machine_ids", lambda *a, **k: ("flamingo",))
    monkeypatch.setattr(bobreport, "is_roster_machine", lambda *a, **k: True)
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "seat_target.0").write_text("", encoding="utf-8")
    bobreport.save_digest(
        tmp_path,
        {
            **bobreport.empty_digest(),
            "machines": {
                "flamingo": {
                    "online": True,
                    "worker_list": [{"nick": "flamingo-cloud1", "state": "idle"}],
                }
            },
        },
    )
    monkeypatch.setattr(ecw, "disable_cloud_scheduled_tasks", lambda *a, **k: [])
    monkeypatch.setattr(ecw, "run_pair", lambda **_kw: None)

    ear = mock.MagicMock()
    ear._cloud_workers_started = False
    ear.args = mock.MagicMock(nick="bob-flamingo", host="127.0.0.1", port=6697, password="")
    ear.original_nick = "bob-flamingo"
    ear._shop_channel.return_value = "#flamingo"
    ear._install_root.return_value = tmp_path
    ear.home = tmp_path
    ear.live_nick = "bob-flamingo"

    import irc_agent

    with mock.patch.object(irc_agent, "info", side_effect=lambda _m: None):
        ecw.start_from_ear(ear)
    ent = bobreport.load_digest(tmp_path)["machines"]["flamingo"]
    assert ent.get("seat_target") == 0
    assert ent.get("worker_list") == []