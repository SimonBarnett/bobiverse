"""FR #14932: intake idle_with_open_work probe must match non-chair live /report starve."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import idle_seats  # noqa: E402


def test_fr14932_probe_uses_non_chair_overlay_when_chair_local_silent(monkeypatch):
    """Chair-local check may be silent while live /report still shows idle+offerable."""
    live_doc = {
        "ts": "2026-12-31T00:00:00Z",
        "queue": {"unaccepted": [{"id": "FR #14932"}], "offerable_count": 1},
        "machines": {
            "flamingo": {"online": True, "workers": [{"nick": "flamingo-1", "state": "idle"}]},
        },
    }
    overlay_calls: list[dict] = []

    def _fake_check(_args):
        return (
            {
                "ok": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
            },
            idle_seats.EXIT_OK,
        )

    def _fake_overlay(chair, digest, **kwargs):
        overlay_calls.append({"require_missing_queue": kwargs.get("require_missing_queue")})
        return {
            "non_chair_overlay": True,
            "live_report_ts": live_doc["ts"],
        }

    def _fake_live_report(chair, digest, qpath, *, require_missing_queue=True, report=None):
        assert require_missing_queue is False
        return (
            {
                "idle_seats": [{"nick": "flamingo-1", "state": "idle"}],
                "offerable_for_live_seats": 1,
                "findings": [idle_seats.IDLE_WITH_OPEN_WORK_FP],
                "fingerprint": idle_seats.IDLE_WITH_OPEN_WORK_FP,
                "non_chair_overlay": True,
            },
            idle_seats.EXIT_FINDING,
        )

    monkeypatch.setattr(idle_seats, "check", _fake_check)
    monkeypatch.setattr(idle_seats, "_check_live_report", _fake_live_report)
    import _common as common

    monkeypatch.setattr(common, "fetch_live_report", lambda: live_doc)
    monkeypatch.setattr(common, "live_report_is_fresh", lambda _doc, **_: True)
    monkeypatch.setattr(common, "non_chair_overlay", _fake_overlay)
    monkeypatch.setattr(idle_seats, "_live_report_unusable", lambda _doc, _ov: False)

    assert idle_seats.probe_idle_with_open_starve_for_receipt_reconcile() is True
    assert overlay_calls and overlay_calls[0]["require_missing_queue"] is False