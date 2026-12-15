"""FR #14810: idle_with_open_work receipt close only on verified heal (no repeat intake)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import idle_seats  # noqa: E402
import idle_with_open_work_receipt as iwowr  # noqa: E402
import stall_filer as sf  # noqa: E402


def test_fr14810_probe_treats_unusable_live_report_as_still_starved():
    payload = {
        "ok": False,
        "findings": [idle_seats._MISSING_LOCAL_QUEUE_FINDING],
        "fingerprint": idle_seats.MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP,
        "idle_seats": [],
        "offerable_for_live_seats": 0,
    }
    assert (
        idle_seats.idle_with_open_starve_still_active(payload, idle_seats.EXIT_FINDING)
        is True
    )


def test_fr14810_probe_treats_unusable_live_report_via_receipt(monkeypatch):
    def _unusable(_args):
        return (
            {
                "findings": [idle_seats._MISSING_LOCAL_QUEUE_FINDING],
                "fingerprint": idle_seats.MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
            },
            idle_seats.EXIT_FINDING,
        )

    monkeypatch.setattr(idle_seats, "check", _unusable)
    assert iwowr.default_probe_idle_with_open_starve_active() is True


def test_fr14810_stall_filer_keeps_fingerprint_on_close_error(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    sf.save_state(
        home,
        {
            "fps": {sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 14810, "last_at": 1.0}},
            "hour": 0,
            "hour_count": 0,
        },
    )

    def _boom(*_a, **_k):
        raise RuntimeError("api down")

    acts = sf.maybe_close_healed_idle_with_open_work_intakes(
        starve_active=False,
        home=home,
        list_open_issues=lambda _r: [
            {
                "number": 14810,
                "state": "open",
                "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
                "body": "Fingerprint: idle_with_open_work",
            }
        ],
        close_issue=_boom,
    )
    assert any(a.get("action") == "close_error" for a in acts)
    assert sf.IDLE_WITH_OPEN_WORK_FP in sf.load_state(home).get("fps", {})


def test_fr14810_stall_filer_keeps_fingerprint_when_close_fails_despite_list_error(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    sf.save_state(
        home,
        {
            "fps": {sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 14810, "last_at": 1.0}},
            "hour": 0,
            "hour_count": 0,
        },
    )

    def _list_boom(_repo):
        raise OSError("rate limit")

    def _close_boom(*_a, **_k):
        raise RuntimeError("api down")

    acts = sf.maybe_close_healed_idle_with_open_work_intakes(
        starve_active=False,
        home=home,
        list_open_issues=_list_boom,
        close_issue=_close_boom,
    )
    assert any(a.get("action") == "list_error" for a in acts)
    assert any(a.get("action") == "close_error" for a in acts)
    assert not any(a.get("action") == "closed" for a in acts)
    assert sf.IDLE_WITH_OPEN_WORK_FP in sf.load_state(home).get("fps", {})