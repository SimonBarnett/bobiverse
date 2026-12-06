"""FR #13143: bored-latency stable keys and heal for <machine>-copilot<N> shop seats."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import stall_detectors as sd


def test_fr13143_copilot_slot_is_stable_bored_key():
    assert sd._bored_latency_stable_key("redqueen-copilot1") == "redqueen-copilot1"
    assert sd._bored_latency_stable_key("redqueen-copilot2") == "redqueen-copilot2"
    assert sd._bored_latency_stable_key("marchhare-copilot1") == "marchhare-copilot1"
    assert sd._bored_latency_stable_key("redqueen-14160") == "redqueen"


def test_fr13143_detect_bored_latency_copilot_finding():
    now = 4_000_000.0
    lag = sd.BORED_LATENCY_S + 100
    nick = "redqueen-copilot1"
    snap = {
        "now": now,
        "idle": {nick},
        "last_bored": {nick: now - lag},
        "unaccepted": [],
        "accepted": [],
    }
    found = sd.detect_bored_latency(snap)
    assert len(found) == 1
    assert found[0]["key"] == "redqueen-copilot1"
    assert found[0]["title"] == "stall:bored-latency:redqueen-copilot1"
    assert found[0]["evidence"]["nick"] == nick


def test_fr13143_seat_machine_id_resolves_copilot_host():
    assert gitclaim._seat_machine_id("redqueen-copilot1") == "redqueen"


def test_fr13143_enqueue_recycleseat_resolves_copilot_machine(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"redqueen"})
    assert gitclaim.enqueue_recycleseat_shop_only(tmp_path, "redqueen-copilot1") is None
    outbox = tmp_path / "chair-outbox.txt"
    if not outbox.is_file():
        outbox = Path(bobreport.fleet_digest_home(tmp_path)) / "chair-outbox.txt"
    text = outbox.read_text(encoding="utf-8") if outbox.is_file() else ""
    assert "PRIVMSG #redqueen :!recycleseat redqueen-copilot1 redqueen" in text


def test_fr13143_recycleseat_copilot_queues_drain_not_tray(tmp_path: Path, monkeypatch):
    import recycleseat as rs

    monkeypatch.setattr(
        rs.sw,
        "tray_alive",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no tray for copilot")),
    )
    root = tmp_path / "bob"
    root.mkdir()
    qdir = rs.queue_dir(root)
    dec = rs.decide(
        body="!recycleseat redqueen-copilot1 redqueen",
        nick="jeeves",
        account=None,
        channel="#redqueen",
        local_machine="redqueen",
        qdir=qdir,
        install_root=root,
        home=tmp_path,
        machine_of_nick=lambda n: "redqueen",
        owners={"simon"},
        write=True,
    )
    assert dec is not None
    assert dec.ok
    assert "copilot drain" in dec.line
    assert (root / "run" / "seats-drain" / "redqueen-copilot1.json").is_file()