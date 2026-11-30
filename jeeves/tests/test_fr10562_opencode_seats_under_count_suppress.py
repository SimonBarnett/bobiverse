"""FR #10562 / #10578: suppress opencode under-count on seat_target=0 / fuel-hold / offline."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def _under_count_fixture(flamingo: dict | None = None, redqueen: dict | None = None) -> dict:
    machines: dict = {}
    if flamingo is not None:
        machines["flamingo"] = flamingo
    if redqueen is not None:
        machines["redqueen"] = redqueen
    return {
        "machines": machines,
        "opencode": {
            "windows": {
                "week": {"status": "known", "remaining_pct": 62, "limited": False},
                "rolling": {"status": "known", "remaining_pct": 100, "limited": False},
            }
        },
    }


def test_under_count_suppressed_seat_target_zero(monkeypatch, tmp_path: Path):
    doc = _under_count_fixture(
        flamingo={"online": True, "seat_target": 0, "workers": {}},
        redqueen={"online": False, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo,redqueen")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 0, payload
    assert payload["ok"] is True
    assert not any("under-count" in f for f in payload["findings"])
    assert payload["under_count"] == []
    reasons = {row["machine"]: row["reason"] for row in payload["under_count_suppressed"]}
    assert reasons["flamingo"] == "seat_target=0"
    assert reasons["redqueen"] == "offline"


def test_under_count_suppressed_fuel_hold_status(monkeypatch, tmp_path: Path):
    doc = _under_count_fixture(
        flamingo={
            "online": True,
            "status": "out_of_fuel",
            "out_of_tokens": True,
            "workers": {},
        },
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 0, payload
    assert payload["under_count_suppressed"][0]["reason"] == "fuel_hold"


def test_under_count_suppressed_empty_online_disabled(monkeypatch, tmp_path: Path):
    doc = _under_count_fixture(
        flamingo={"online": True, "empty_online_disabled": True, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 0, payload
    assert payload["under_count_suppressed"][0]["reason"] == "fuel_hold"


def test_under_count_still_fails_when_actionable(monkeypatch, tmp_path: Path):
    doc = _under_count_fixture(
        flamingo={"online": True, "seat_target": 2, "workers": {}},
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 1, payload
    assert any("under-count machine=flamingo" in f for f in payload["findings"])