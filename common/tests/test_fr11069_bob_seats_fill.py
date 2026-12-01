"""FR #11069 (digest #11067 S1 / S4 start): !seats fills agent starts up to stored max."""
from __future__ import annotations

import json
import time
from pathlib import Path

import bob_seats as bs
import startworker as sw


def _ready_qdir(install: Path) -> Path:
    qdir = install / "run" / "startworker"
    qdir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for name in (sw.ALIVE_FILE, sw.ENGINE_ALIVE_FILE):
        p = qdir / name
        p.write_text("ok\n", encoding="utf-8")
        import os

        os.utime(p, (now, now))
    return qdir


def _decide(
    tmp_path: Path,
    *,
    body: str,
    channel: str = "#flamingo",
    write: bool = True,
    ready_tray: bool = False,
) -> tuple[bs.Decision | None, Path, Path]:
    bridge = tmp_path / "bridge"
    bridge.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "install"
    install.mkdir(parents=True, exist_ok=True)
    qdir = _ready_qdir(install) if ready_tray else install / "run" / "startworker"
    if not ready_tray:
        qdir.mkdir(parents=True, exist_ok=True)
    e = {"BOB_BRIDGE_HOME": str(bridge)}
    dec = bs.decide(
        body=body,
        nick="simon",
        account="simon",
        channel=channel,
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        write=write,
        env=e,
        procs=lambda: [],
    )
    return dec, install, bridge


def test_s1_seats_on_queues_two(tmp_path: Path):
    d, install, _b = _decide(tmp_path, body="!seats ON", ready_tray=True)
    assert d is not None and d.ok and d.line == "ACK seats max 2 0/2"
    assert bs.read_stored_max(install) == 2
    reqs = list((install / "run" / "startworker").glob("req-*.json"))
    assert len(reqs) == 2
    for p in reqs:
        doc = json.loads(p.read_text(encoding="utf-8"))
        assert doc["mode"] == "agent"


def test_s4_seats_4_not_clamped_to_hard_max(tmp_path: Path):
    assert sw.HARD_MAX_WORKERS == 2
    d, install, _b = _decide(tmp_path, body="!seats 4", ready_tray=True)
    assert d is not None and d.ok and d.target == 4
    assert len(list((install / "run" / "startworker").glob("req-*.json"))) == 4


def test_clear_qdir_disable_before_queue(tmp_path: Path):
    install = tmp_path / "install"
    qdir = _ready_qdir(install)
    (qdir / sw.DISABLE_FILE).write_text("off\n", encoding="utf-8")
    d = bs.decide(
        body="!seats 2",
        nick="simon",
        account="simon",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        procs=lambda: [],
        env={"BOB_BRIDGE_HOME": str(tmp_path / "bridge")},
    )
    assert d is not None and d.ok
    assert not (qdir / sw.DISABLE_FILE).is_file()
    assert len(list(qdir.glob("req-*.json"))) == 2


def test_startworker_uses_stored_seat_max(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    (install / "config").mkdir(parents=True, exist_ok=True)
    (install / "config" / "seat_target").write_text("4\n", encoding="utf-8")
    qdir = _ready_qdir(install)
    gate = sw.StartGate()
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 0)
    dec = sw.decide(
        body="!startworker agent",
        nick="simon",
        account="simon",
        channel="flamingo",
        local_machine="flamingo",
        gate=gate,
        qdir=qdir,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        procs=lambda: [],
    )
    assert dec is not None and dec.ok
    assert "IRC-agents 1/4" in dec.line


def test_startworker_nack_at_stored_max(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    (install / "config").mkdir(parents=True, exist_ok=True)
    (install / "config" / "seat_target").write_text("2\n", encoding="utf-8")
    qdir = _ready_qdir(install)
    monkeypatch.setattr(sw, "count_irc_agent_seats", lambda **kw: 2)
    dec = sw.decide(
        body="!startworker agent",
        nick="simon",
        account="simon",
        channel="flamingo",
        local_machine="flamingo",
        gate=sw.StartGate(max_workers=2),
        qdir=qdir,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        procs=lambda: [],
    )
    assert dec is not None and not dec.ok and dec.reason == "cap"
    assert "max 2 workers" in dec.line


def test_tray_missing_nack_matches_startworker_tone(tmp_path: Path):
    d, _install, _b = _decide(tmp_path, body="!seats 2", ready_tray=False)
    assert d is not None and not d.ok
    assert d.line.startswith("NACK seats:")
    assert "tray" in d.line.lower()