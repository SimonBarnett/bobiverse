"""MRB #10633 hostile pins: empty_online_disabled + machine_entry lookup."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def test_under_count_suppressed_empty_online_disabled():
    assert oc.under_count_suppressed({"empty_online_disabled": True, "online": True}) == "fuel_hold"


def test_machine_entry_case_insensitive():
    doc = {"machines": {"Flamingo": {"online": True, "seat_target": 0}}}
    ent = oc.machine_entry(doc, "flamingo")
    assert ent is not None
    assert oc.under_count_suppressed(ent) == "seat_target=0"


def test_check_suppressed_empty_online_no_under_count_finding(monkeypatch, tmp_path: Path):
    doc = {
        "machines": {
            "flamingo": {"online": True, "empty_online_disabled": True, "workers": {}},
        },
        "opencode": {"windows": {"week": {"limited": False}}},
    }
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    args = SimpleNamespace(chair_home="", digest_home="", dry_run=False)
    payload, code = oc.check(args)
    assert code == 0, payload
    assert payload["under_count_suppressed"][0]["reason"] == "fuel_hold"