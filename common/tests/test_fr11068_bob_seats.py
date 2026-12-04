"""FR #11068 (digest #11067 S5/S6): shop-only !seats stores agent-seat max."""
from __future__ import annotations

import json
import time
from pathlib import Path

import bob_seats as bs
import startworker as sw


def _stamp_tray(qdir: Path) -> None:
    now = time.time()
    import os

    for name in (sw.ALIVE_FILE, sw.ENGINE_ALIVE_FILE):
        p = qdir / name
        p.write_text("ok\n", encoding="utf-8")
        os.utime(p, (now, now))


def _decide(
    tmp_path: Path,
    *,
    body: str,
    channel: str = "#flamingo",
    write: bool = True,
    env: dict | None = None,
    tray: bool = False,
):
    bridge = tmp_path / "bridge"
    bridge.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "install"
    install.mkdir(parents=True, exist_ok=True)
    qdir = install / "run" / "startworker"
    qdir.mkdir(parents=True, exist_ok=True)
    if tray:
        _stamp_tray(qdir)
    e = {"BOB_BRIDGE_HOME": str(bridge)}
    if env:
        e.update(env)
    return bs.decide(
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
    ), install, bridge


def test_parse_on_off_n():
    assert bs.parse("!seats cursor ON") == ("set", "cursor", "on")
    assert bs.parse("!seats cursor off") == ("set", "cursor", 0)
    assert bs.parse("!seats cursor 4") == ("set", "cursor", 4)
    assert bs.parse("!seats cursor 0") == ("set", "cursor", 0)
    assert bs.parse("!seats") == ("status", "both")
    assert bs.parse("!seats MAYBE") == "usage"
    assert bs.parse("!startworker agent") is None


def test_s5_bare_reports_count_and_syntax(tmp_path: Path):
    d, install, bridge = _decide(tmp_path, body="!seats")
    assert d is not None and d.ok and d.reason == "status"
    assert "cursor pool" in d.line and "copilot pool" in d.line
    assert read_stored(install, bridge) is None


def test_s5_usage_nack_no_store(tmp_path: Path):
    d2, install2, bridge2 = _decide(tmp_path, body="!seats MAYBE")
    assert d2 is not None and not d2.ok and d2.line == bs.USAGE_NACK
    assert read_stored(install2, bridge2) is None


def read_stored(install: Path, bridge: Path) -> int | None:
    v = bs.read_stored_max(install)
    if v is not None:
        return v
    cfg = bridge / "config.json"
    if cfg.is_file():
        doc = json.loads(cfg.read_text(encoding="utf-8"))
        return int(doc.get("seat_target"))
    return None


def test_s6_bobiverse_silent_no_store(tmp_path: Path):
    d, install, bridge = _decide(tmp_path, body="!seats cursor ON", channel="#bobiverse", write=True)
    assert d is not None and d.silent
    assert d.line == ""
    assert read_stored(install, bridge) is None
    assert not (install / "config" / "seat_target").is_file()
    assert not (bridge / "config.json").is_file()
    assert not list((install / "run" / "startworker").glob("req-*.json"))


def test_s6_wonderland_silent_no_store(tmp_path: Path):
    """Digest #11067 S6: any non-shop channel stays silent with no store."""
    d, install, bridge = _decide(tmp_path, body="!seats cursor ON", channel="#wonderland", write=True)
    assert d is not None and d.silent
    assert read_stored(install, bridge) is None


def test_store_on_off_n(tmp_path: Path):
    d, install, bridge = _decide(tmp_path, body="!seats cursor ON", tray=True)
    assert d is not None and d.ok and d.target == 2
    assert read_stored(install, bridge) == 2

    d, install, bridge = _decide(tmp_path, body="!seats cursor OFF", tray=True)
    assert d.ok and d.target == 0
    assert read_stored(install, bridge) == 0
    assert (install / "run" / "seat_target.0").is_file()

    d, install, bridge = _decide(tmp_path, body="!seats cursor 4", tray=True)
    assert d.ok and d.target == 4
    assert read_stored(install, bridge) == 4
    assert not (install / "run" / "seat_target.0").is_file()


def test_not_clamped_above_hard_cap(tmp_path: Path):
    assert sw.HARD_MAX_WORKERS == 2
    d, install, bridge = _decide(tmp_path, body="!seats cursor 5", tray=True)
    assert d is not None and d.ok and d.target == 5
    assert read_stored(install, bridge) == 5


def test_no_startworker_req_file_without_tray(tmp_path: Path):
    d, install, _bridge = _decide(tmp_path, body="!seats cursor 2")
    assert d is not None and d.ok
    assert d.spawning == ["flamingo-cursor1", "flamingo-cursor2"]
    qdir = install / "run" / "startworker"
    assert not list(qdir.glob("req-*.json"))
    assert bs.read_stored_max(install) == 2


def test_auth_matches_startworker_denied(tmp_path: Path):
    d, _install, _bridge = _decide(tmp_path, body="!seats cursor ON", write=False)
    assert d is not None and d.ok
    d2 = bs.decide(
        body="!seats cursor ON",
        nick="random",
        account="",
        channel="#flamingo",
        local_machine="flamingo",
        install_root=tmp_path,
        machine_of_nick=lambda n: None,
        write=False,
    )
    assert d2 is not None and not d2.ok and d2.reason == "unverified"