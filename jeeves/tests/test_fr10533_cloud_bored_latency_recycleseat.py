"""FR #10533: bored-latency heal must !recycleseat Cursor cloud shop nicks."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import stall_detectors as sd


def test_fr10533_bored_latency_stable_key_per_cloud_slot():
    assert sd._bored_latency_stable_key("marchhare-cloud1") == "marchhare-cloud1"
    assert sd._bored_latency_stable_key("marchhare-cloud2") == "marchhare-cloud2"
    assert sd._bored_latency_stable_key("marchhare-14160") == "marchhare"


def test_fr10533_enqueue_recycleseat_cloud_nick(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    skip = gitclaim.enqueue_recycleseat_shop_only(tmp_path, "marchhare-cloud1")
    assert skip is None, skip
    outbox = tmp_path / "chair-outbox.txt"
    if not outbox.is_file():
        outbox = Path(bobreport.fleet_digest_home(tmp_path)) / "chair-outbox.txt"
    text = outbox.read_text(encoding="utf-8") if outbox.is_file() else ""
    assert "!recycleseat marchhare-cloud1 marchhare" in text, text
    assert "PRIVMSG #marchhare :" in text


def test_fr10533_heal_bored_latency_recycleseat_cloud(tmp_path, monkeypatch):
    nick = "marchhare-cloud1"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [{"nick": nick, "state": "idle"}]
    bobreport.save_digest(tmp_path, digest)
    install = tmp_path / "install"
    install.mkdir()
    now = 1_700_000.0
    lines = gitclaim.heal_bored_latency(
        tmp_path,
        idle={nick},
        last_bored={nick: now - 398},
        now=now,
        install_root=install,
    )
    assert any("bored-latency recycleseat=marchhare-cloud1" in x for x in lines), lines
    assert not any("recycle_skipped:no_machine" in x for x in lines), lines