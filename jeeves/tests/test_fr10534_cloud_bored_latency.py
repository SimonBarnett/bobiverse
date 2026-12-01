"""FR #10534: bored-latency for Cursor cloud shop seats (marchhare-cloud2 class)."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import stall_detectors as sd


def test_fr10534_cloud_slot_is_stable_bored_key():
    assert sd._bored_latency_stable_key("marchhare-cloud2") == "marchhare-cloud2"
    assert sd._bored_latency_stable_key("marchhare-cloud1") == "marchhare-cloud1"
    now = 2_000_000.0
    lag = sd.BORED_LATENCY_S + 50
    snap = {
        "now": now,
        "idle": {"marchhare-cloud1", "marchhare-cloud2"},
        "last_bored": {
            "marchhare-cloud1": now - lag,
            "marchhare-cloud2": now - lag - 5,
        },
        "unaccepted": [],
        "accepted": [],
    }
    found = sd.detect_bored_latency(snap)
    assert {f["key"] for f in found} == {"marchhare-cloud1", "marchhare-cloud2"}
    assert found[0]["title"] == "stall:bored-latency:marchhare-cloud1"


def test_fr10534_pid_seat_still_keys_per_machine():
    assert sd._bored_latency_stable_key("redqueen-14160") == "redqueen"


def test_fr10534_enqueue_recycleseat_resolves_cloud_machine(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    assert (
        gitclaim.enqueue_recycleseat_shop_only(tmp_path, "marchhare-cloud2") is None
    )
    outbox = tmp_path / "chair-outbox.txt"
    if not outbox.is_file():
        outbox = Path(bobreport.fleet_digest_home(tmp_path)) / "chair-outbox.txt"
    text = outbox.read_text(encoding="utf-8") if outbox.is_file() else ""
    assert "PRIVMSG #marchhare :!recycleseat marchhare-cloud2 marchhare" in text


def test_fr10534_heal_cloud_uses_nudge_not_recycleseat(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    nicks: list[str] = []

    def _nudge(home, nick, *, lag_s=None):
        nicks.append(nick)
        return None

    monkeypatch.setattr(gitclaim, "enqueue_cloud_bored_nudge", _nudge)
    monkeypatch.setattr(
        gitclaim,
        "enqueue_recycleseat_shop_only",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no recycle for cloud")),
    )
    now = 3_000_000.0
    nick = "marchhare-cloud2"
    lines = gitclaim.heal_bored_latency(
        tmp_path,
        idle={nick},
        last_bored={nick: now - 400},
        now=now,
    )
    assert nicks == [nick]
    assert any(f"nudge={nick}" in x for x in lines), lines


def test_fr10534_healed_nick_parser_accepts_nudge():
    from chair_health import healed_bored_nicks

    healed = healed_bored_nicks(["bored-latency nudge=marchhare-cloud2 lag_s=398"])
    assert "marchhare-cloud2" in healed