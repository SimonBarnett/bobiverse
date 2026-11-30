"""FR #10562: opencode_seats skips under-count on fuel-hold and offline shops."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def _fixture(machines: dict) -> dict:
    return {"machines": machines, "opencode": {"windows": {"week": {"limited": False}}}}


def test_under_count_suppressed_seat_target_zero():
    assert oc.under_count_suppressed({"seat_target": 0, "online": True}) == "seat_target=0"
    assert oc.under_count_suppressed({"seat_target": 0}) == "seat_target=0"


def test_under_count_suppressed_offline():
    assert oc.under_count_suppressed({"online": False, "seat_target": 2}) == "offline"


def test_under_count_not_suppressed_when_online_no_hold():
    assert oc.under_count_suppressed({"online": True, "seat_target": 2}) is None
    assert oc.under_count_suppressed({"online": True}) is None


def test_check_ok_when_flamingo_fuel_hold_and_redqueen_offline(
    monkeypatch, tmp_path: Path
):
    doc = _fixture(
        {
            "flamingo": {"online": True, "seat_target": 0, "workers": {}},
            "redqueen": {"online": False, "workers": {}},
        }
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
    assert payload["findings"] == []
    assert payload["under_count"] == []
    skipped = {r["machine"]: r["suppressed"] for r in payload["under_count_skipped"]}
    assert skipped == {"flamingo": "seat_target=0", "redqueen": "offline"}


def test_check_finding_when_online_expect_unmet(monkeypatch, tmp_path: Path):
    doc = _fixture(
        {
            "marchhare": {
                "online": True,
                "seat_target": 2,
                "workers": {
                    "1": {
                        "nick": "marchhare-1",
                        "kind": "opencode",
                        "state": "idle",
                        "updated": "2026-11-30T00:00:00Z",
                    }
                },
            }
        }
    )
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "marchhare")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 1
    assert any("under-count" in f and "marchhare" in f for f in payload["findings"])
    assert payload["under_count_skipped"] == []