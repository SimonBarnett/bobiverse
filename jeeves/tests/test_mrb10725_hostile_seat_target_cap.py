"""MRB #10725: digest seat_target=1 caps opencode under-count vs global expect=2."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def test_under_count_ok_when_have_meets_capped_seat_target(monkeypatch, tmp_path: Path):
    doc = {
        "machines": {
            "flamingo": {
                "online": True,
                "seat_target": 1,
                "workers": {
                    "1": {
                        "kind": "opencode",
                        "state": "idle",
                        "nick": "flamingo-1",
                        "machine": "flamingo",
                    }
                },
            },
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
