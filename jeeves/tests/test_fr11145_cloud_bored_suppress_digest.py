"""FR #11145: skip bored-latency for cloud nicks when digest says seats off."""
from __future__ import annotations

import stall_detectors as sd


def _cloud_bored_snap(*, last_bored_lag_s: float = 280.0):
    now = 2_000_000.0
    lag = sd.BORED_LATENCY_S + 50
    return {
        "now": now,
        "idle": {"flamingo-cloud1", "flamingo-cloud2"},
        "last_bored": {
            "flamingo-cloud1": now - lag,
            "flamingo-cloud2": now - last_bored_lag_s,
        },
        "unaccepted": [],
        "accepted": [],
        "machines": {
            "flamingo": {
                "online": True,
                "seat_target": 0,
                "worker_list": [],
            }
        },
    }


def test_fr11145_detect_bored_latency_skips_cloud_when_seat_target_zero():
    assert sd.detect_bored_latency(_cloud_bored_snap()) == []


def test_fr11145_detect_bored_latency_skips_cloud_when_empty_online_disabled():
    snap = _cloud_bored_snap()
    del snap["machines"]["flamingo"]["seat_target"]
    snap["machines"]["flamingo"]["empty_online_disabled"] = True
    assert sd.detect_bored_latency(snap) == []


def test_fr11145_detect_bored_latency_still_fires_when_cloud_active():
    now = 2_000_000.0
    lag = sd.BORED_LATENCY_S + 40
    snap = {
        "now": now,
        "idle": {"marchhare-cloud2"},
        "last_bored": {"marchhare-cloud2": now - lag},
        "unaccepted": [],
        "accepted": [],
        "machines": {
            "marchhare": {
                "online": True,
                "seat_target": 2,
                "worker_list": [{"nick": "marchhare-cloud2", "state": "idle"}],
            }
        },
    }
    found = sd.detect_bored_latency(snap)
    assert len(found) == 1
    assert found[0]["key"] == "marchhare-cloud2"
    assert found[0]["title"] == "stall:bored-latency:marchhare-cloud2"