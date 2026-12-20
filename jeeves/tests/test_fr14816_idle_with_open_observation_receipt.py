"""FR #14816: defer idle_with_open receipt close on uncertain local observations."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import idle_seats  # noqa: E402
import stall_filer as sf  # noqa: E402


def test_fr14816_starve_probe_treats_observation_uncertain_as_still_starved():
    payload = {
        "ok": True,
        "observation_uncertain": True,
        "idle_seats": [],
        "offerable_for_live_seats": 0,
        "findings": [],
    }
    assert idle_seats.idle_with_open_starve_still_active(payload, idle_seats.EXIT_OK) is True


def test_fr14816_maybe_mark_uncertain_when_local_digest_missing(tmp_path):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    payload = {"source": "local", "machines": None, "notes": []}
    idle_seats._maybe_mark_observation_uncertain_local(
        payload,
        digest,
        overlay_meta={"non_chair_overlay": True},
    )
    assert payload.get("observation_uncertain") is True


def test_fr14816_main_skips_receipt_close_when_observation_uncertain(
    tmp_path, monkeypatch
):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    cleared_calls: list[str] = []

    def _fake_clear(*_a, **_k):
        cleared_calls.append("yes")
        return []

    monkeypatch.setattr(
        idle_seats, "_chair_clear_idle_with_open_when_healed", _fake_clear
    )
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda _a: (
            {
                "ok": True,
                "observation_uncertain": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
                "notes": [],
            },
            idle_seats.EXIT_OK,
        ),
    )

    code = idle_seats.main(
        ["--chair-home", str(chair), "--digest-home", str(digest), "--no-intervene"]
    )
    assert code == idle_seats.EXIT_OK
    assert cleared_calls == []


def test_fr14816_maybe_clear_when_verified_healed(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    calls: list[str] = []

    def _fake_clear(_chair, _digest, findings):
        calls.append("clear")
        return []

    monkeypatch.setattr(idle_seats, "_chair_clear_idle_with_open_when_healed", _fake_clear)
    monkeypatch.setattr(
        idle_seats,
        "probe_idle_with_open_starve_for_receipt_reconcile",
        lambda _a: False,
    )
    payload = {
        "ok": True,
        "source": "live_report",
        "idle_seats": [],
        "offerable_for_live_seats": 0,
        "findings": [],
    }
    out = idle_seats.maybe_clear_idle_with_open_receipt_when_verified(
        chair, digest, payload, idle_seats.EXIT_OK
    )
    assert out == []
    assert calls == ["clear"]


def test_fr14816_stall_filer_state_kept_when_clear_deferred(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    sf.save_state(
        chair,
        {
            "fps": {sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 14816, "last_at": 1.0}},
            "hour": 0,
            "hour_count": 0,
        },
    )
    payload = {
        "ok": True,
        "observation_uncertain": True,
        "idle_seats": [],
        "offerable_for_live_seats": 0,
        "findings": [],
    }
    idle_seats.maybe_clear_idle_with_open_receipt_when_verified(
        chair, digest, payload, idle_seats.EXIT_OK
    )
    assert sf.IDLE_WITH_OPEN_WORK_FP in sf.load_state(chair).get("fps", {})