"""FR #10562: opencode_seats must not FAIL under-count on seat_target=0 / fuel-hold."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def _args():
    return SimpleNamespace(chair_home="", digest_home="", dry_run=False)


def _fixture_flamingo_redqueen(
    *,
    flamingo: dict | None = None,
    redqueen: dict | None = None,
) -> dict:
    return {
        "machines": {
            "flamingo": flamingo
            if flamingo is not None
            else {"online": True, "workers": {}},
            "redqueen": redqueen
            if redqueen is not None
            else {"online": True, "workers": {}},
        },
        "opencode": {
            "windows": {
                "week": {"limited": False, "remaining_pct": 62},
                "rolling": {"limited": False, "remaining_pct": 100},
            }
        },
    }


def test_seat_target_zero_skips_under_count(monkeypatch, tmp_path: Path):
    doc = _fixture_flamingo_redqueen(
        flamingo={"online": True, "seat_target": 0, "workers": {}},
        redqueen={"online": False, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo,redqueen")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    payload, code = oc.check(_args())
    assert code == 0, payload
    assert payload["ok"] is True
    assert payload["under_count"] == []
    assert len(payload["under_count_skipped"]) == 2
    reasons = {row["machine"]: row["reason"] for row in payload["under_count_skipped"]}
    assert reasons["flamingo"] == "seat_target=0"
    assert reasons["redqueen"] == "offline"
    assert not any("under-count" in f for f in payload.get("findings") or [])


def test_fuel_hold_flag_skips_under_count(monkeypatch, tmp_path: Path):
    doc = _fixture_flamingo_redqueen(
        flamingo={"online": True, "fuel_hold": True, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    payload, code = oc.check(_args())
    assert code == 0, payload
    assert payload["under_count_skipped"][0]["reason"] == "fuel-hold"


def test_under_count_still_fails_when_online_and_no_hold(monkeypatch, tmp_path: Path):
    doc = _fixture_flamingo_redqueen(
        flamingo={"online": True, "seat_target": 2, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    payload, code = oc.check(_args())
    assert code == 1, payload
    assert any("under-count" in f for f in payload["findings"])
    assert payload["under_count_skipped"] == []