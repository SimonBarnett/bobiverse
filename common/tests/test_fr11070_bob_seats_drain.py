"""FR #11070 (digest #11067 S2/S3/S4 drain): shrink agent seats without taskkill."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import bob_seats as bs
import seat_drain as sd
import startworker as sw


def _stamp_tray(qdir: Path) -> None:
    now = time.time()
    for name in (sw.ALIVE_FILE, sw.ENGINE_ALIVE_FILE):
        p = qdir / name
        p.write_text("ok\n", encoding="utf-8")
        os.utime(p, (now, now))


def _live(nicks: list[str], machine: str = "flamingo"):
    return [{"nick": n, "machine": machine, "pid": 1000 + i, "mode": "agent"} for i, n in enumerate(nicks)]


def test_pick_highest_cloud_first():
    live = ["flamingo-cloud1", "flamingo-cloud2", "flamingo-grok"]
    victims = sd.pick_drain_victims(live, 1, "flamingo")
    assert victims == ["flamingo-cloud2", "flamingo-cloud1"]


def test_s4_drain_only_higher_cloud(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir(parents=True)
    install = tmp_path / "install"
    install.mkdir(parents=True)
    (install / "run" / "startworker").mkdir(parents=True)
    env = {"BOB_BRIDGE_HOME": str(bridge)}

    monkeypatch.setattr(bs, "live_agent_nick_list", lambda machine, **kw: ["flamingo-cloud1", "flamingo-cloud2"])

    d = bs.decide(
        body="!seats 1",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        env=env,
    )
    assert d is not None and d.ok
    assert d.line == "ACK seats max 1 draining flamingo-cloud2"
    assert d.draining == ["flamingo-cloud2"]
    marker = sd.marker_path(install, "flamingo-cloud2")
    assert marker.is_file()
    assert not sd.marker_path(install, "flamingo-cloud1").is_file()
    assert not (sw.queue_dir(install) / sw.DISABLE_FILE).is_file()


def test_s2_off_sets_disable_and_drains_all(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    install.mkdir(parents=True)
    (install / "run" / "startworker").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    monkeypatch.setattr(
        bs,
        "live_agent_nick_list",
        lambda machine, **kw: ["flamingo-cloud1", "flamingo-cloud2"],
    )
    d = bs.decide(
        body="!seats OFF",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        env={"BOB_BRIDGE_HOME": str(bridge)},
    )
    assert d is not None and d.ok and d.target == 0
    assert "draining" in d.line
    assert set(d.draining) == {"flamingo-cloud1", "flamingo-cloud2"}
    disable = sw.queue_dir(install) / sw.DISABLE_FILE
    assert disable.is_file()


def test_no_drain_when_at_or_below_target(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    install.mkdir(parents=True)
    qdir = install / "run" / "startworker"
    qdir.mkdir(parents=True)
    _stamp_tray(qdir)
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    monkeypatch.setattr(bs, "live_agent_nick_list", lambda machine, **kw: ["flamingo-cloud1"])
    monkeypatch.setattr(bs, "count_running_agents", lambda machine, **kw: 1)

    d = bs.decide(
        body="!seats 2",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        env={"BOB_BRIDGE_HOME": str(bridge)},
    )
    assert d is not None and d.ok
    assert d.line == "ACK seats max 2 spawning flamingo-cloud2"
    assert d.draining == []
    assert not list(qdir.glob("req-*.json"))


def test_store_still_writes_seat_target(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(bs, "live_agent_nick_list", lambda machine, **kw: [])
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    install = tmp_path / "install"
    install.mkdir(parents=True)
    qdir = install / "run" / "startworker"
    qdir.mkdir(parents=True)
    _stamp_tray(qdir)
    d = bs.decide(
        body="!seats 4",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        env={"BOB_BRIDGE_HOME": str(bridge)},
    )
    assert d is not None and d.ok
    assert (install / "config" / "seat_target").read_text(encoding="utf-8").strip() == "4"
    cfg = json.loads((bridge / "config.json").read_text(encoding="utf-8"))
    assert cfg["seat_target"] == 4