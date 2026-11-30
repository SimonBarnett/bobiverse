"""FR #10672: per-machine expect from digest seat_target; report-only under-count."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def test_expect_seats_for_machine_caps_by_seat_target():
    assert oc.expect_seats_for_machine({"seat_target": 1, "online": True}, 2) == 1
    assert oc.expect_seats_for_machine({"seat_target": 0, "online": True}, 2) == 0
    assert oc.expect_seats_for_machine({"online": True}, 2) == 2


def test_under_count_suppressed_when_seat_target_zero_on_report(monkeypatch, tmp_path: Path):
    doc = {
        "machines": {
            "flamingo": {"online": True, "seat_target": 0, "workers": {}},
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
    assert not any("under-count" in f for f in payload["findings"])