"""FR #10533: bored-latency heal must !recycleseat Cursor cloud shop nicks."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines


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


def test_fr10533_heal_bored_latency_cloud_nudge_not_recycle(tmp_path, monkeypatch):
    """FR #10534 heal path; FR #10533 ensures shop nudge targets the cloud nick."""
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
    assert any("nudge_removed" in x for x in lines), lines
    assert not any(f"nudge={nick}" in x for x in lines), lines
    text = (tmp_path / "chair-outbox.txt")
    if not text.is_file():
        text = Path(bobreport.fleet_digest_home(tmp_path)) / "chair-outbox.txt"
    out = text.read_text(encoding="utf-8") if text.is_file() else ""
    assert "nudge:" not in out
    assert "!recycleseat" not in out