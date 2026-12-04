"""Bare !seats reports the count. Raise spawns *-cloudN. Shrink stays down after the job."""
from __future__ import annotations

from pathlib import Path

import bob_seats as bs
import ear_cloud_workers as ecw
import seat_drain as sd


def test_connected_cloud_nicks_helo_lifecycle():
    nick = "marchhare-cloud9"
    ecw.note_cloud_connected(nick, True)
    try:
        assert nick in ecw.connected_cloud_nicks("marchhare")
        assert nick not in ecw.connected_cloud_nicks("flamingo")
    finally:
        ecw.note_cloud_connected(nick, False)
    assert nick not in ecw.connected_cloud_nicks("marchhare")


def test_count_running_agents_includes_connected_cloud(monkeypatch):
    mid = "marchhare"
    monkeypatch.setattr(bs, "_connected_cloud_nicks", lambda machine: ["marchhare-cloud1"])
    monkeypatch.setattr(bs, "list_live_irc_agent_seats", lambda **kw: [])
    assert bs.count_running_agents(mid, procs=lambda: []) == 1


def test_count_running_agents_skips_marker_double_count(monkeypatch):
    mid = "marchhare"
    monkeypatch.setattr(bs, "_connected_cloud_nicks", lambda machine: ["marchhare-cloud1"])
    monkeypatch.setattr(
        bs,
        "list_live_irc_agent_seats",
        lambda **kw: [{"nick": "marchhare-cloud1", "machine": mid, "pid": 42}],
    )
    assert bs.count_running_agents(mid, procs=lambda: []) == 0


def test_live_agent_nick_list_unions_connected_cloud(monkeypatch):
    mid = "marchhare"
    monkeypatch.setattr(bs, "list_live_irc_agent_seats", lambda **kw: [])
    monkeypatch.setattr(
        bs,
        "_connected_cloud_nicks",
        lambda machine: ["marchhare-cloud1", "marchhare-cloud2"],
    )
    assert bs.live_agent_nick_list(mid) == ["marchhare-cloud1", "marchhare-cloud2"]


def test_status_counts_connected_cloud_seats(tmp_path: Path, monkeypatch):
    install = tmp_path / "install"
    (install / "config").mkdir(parents=True)
    (install / "config" / "seat_target").write_text("3\n", encoding="utf-8")
    import ear_cloud_workers as ecw

    monkeypatch.setattr(
        ecw,
        "connected_cloud_nicks",
        lambda machine="": ["marchhare-cloud1", "marchhare-cloud2", "marchhare-cloud3"],
    )
    d = bs.decide(
        body="!seats",
        nick="simon",
        account="simon",
        channel="#marchhare",
        local_machine="marchhare",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        procs=lambda: [],
    )
    assert d is not None and d.ok
    assert "cursor pool" in d.line and "seats 3/3" in d.line


def test_status_shows_stored_max(tmp_path: Path):
    install = tmp_path / "install"
    (install / "config").mkdir(parents=True)
    (install / "config" / "seat_target").write_text("4\n", encoding="utf-8")
    d = bs.decide(
        body="!seats",
        nick="simon",
        account="simon",
        channel="#marchhare",
        local_machine="marchhare",
        install_root=install,
        machine_of_nick=lambda n: None,
        owners={"simon"},
        procs=lambda: [],
    )
    assert d is not None and d.ok
    assert "cursor pool" in d.line and "seats 0/4" in d.line
    assert bs.read_stored_max(install) == 4


def test_spawn_cloud3_and_up():
    live = ["marchhare-cloud1", "marchhare-cloud2"]
    assert bs.nicks_to_spawn("marchhare", 5, live) == [
        "marchhare-cursor1",
        "marchhare-cursor2",
        "marchhare-cursor3",
        "marchhare-cursor4",
        "marchhare-cursor5",
    ]


def test_shrink_does_not_restart_until_max_allows(tmp_path: Path):
    install = tmp_path / "install"
    sd.queue_drain(install, ["marchhare-cloud4"], by="simon")
    assert bs.should_restart_cloud_seat(
        "marchhare-cloud4", "marchhare", 2, drain_requested=True
    ) is False
    assert bs.should_restart_cloud_seat(
        "marchhare-cloud4", "marchhare", 2, drain_requested=False
    ) is False
    assert bs.should_restart_cloud_seat(
        "marchhare-cloud2", "marchhare", 2, drain_requested=False
    ) is True
    bs.release_drains_at_or_below(install, "marchhare", 4)
    assert sd.is_drain_requested(install, "marchhare-cloud4") is False
