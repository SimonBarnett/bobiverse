"""Bare !seats reports the count. Raise spawns *-cloudN. Shrink stays down after the job."""
from __future__ import annotations

from pathlib import Path

import bob_seats as bs
import seat_drain as sd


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
    assert d.line == "seats 3/3 usage: !seats ON|OFF|<n>"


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
    assert d.line == "seats 0/4 usage: !seats ON|OFF|<n>"
    assert bs.read_stored_max(install) == 4


def test_spawn_cloud3_and_up():
    live = ["marchhare-cloud1", "marchhare-cloud2"]
    assert bs.nicks_to_spawn("marchhare", 5, live) == [
        "marchhare-cloud3",
        "marchhare-cloud4",
        "marchhare-cloud5",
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
