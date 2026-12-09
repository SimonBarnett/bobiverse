"""FR #14200: cursor-only /report rows must not opencode under-count EXIT 1."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import opencode_seats as oc  # noqa: E402


def _live_cursor_doc() -> dict:
    """Shape from GET /bob/v1/report 2026-12-09 (workers list, no worker_list)."""
    cursor_row = {
        "nick": "flamingo-cursor1",
        "state": "idle",
        "work": "",
        "kind": "cursor",
        "start_model": "composer-2.5",
    }
    return {
        "machines": {
            "flamingo": {"online": True, "workers": [cursor_row, {**cursor_row, "nick": "flamingo-cursor2"}]},
            "redqueen": {
                "online": True,
                "workers": [
                    {**cursor_row, "nick": "redqueen-cursor1", "state": "doing"},
                    {**cursor_row, "nick": "redqueen-cursor2", "state": "doing"},
                ],
            },
        },
        "opencode": {"windows": {"week": {"limited": False}}},
    }


def test_worker_kind_set_pid_keyed_cursor():
    ent = {
        "online": True,
        "workers": {
            "1234": {"nick": "flamingo-cursor1", "kind": "cursor"},
            "5678": {"nick": "flamingo-cursor2", "kind": "cursor"},
        },
    }
    assert oc._worker_kind_set(ent) == {"cursor"}
    assert oc.under_count_suppressed(ent) == "kind_not_opencode"


def test_check_live_cursor_shape_no_under_count(monkeypatch, tmp_path: Path):
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(_live_cursor_doc()), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo,redqueen")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    payload, code = oc.check(SimpleNamespace(chair_home="", digest_home="", dry_run=False))
    assert code == 0, payload
    assert payload["under_count"] == []
    assert {r["machine"]: r["reason"] for r in payload["under_count_suppressed"]} == {
        "flamingo": "kind_not_opencode",
        "redqueen": "kind_not_opencode",
    }


def test_check_seat_target_zero_on_exported_report(monkeypatch, tmp_path: Path):
    doc = _live_cursor_doc()
    doc["machines"]["flamingo"]["seat_target"] = 0
    del doc["machines"]["flamingo"]["workers"]
    fix = tmp_path / "report.json"
    fix.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("BOB_OPENCODE_SEATS_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_OPENCODE_MONITOR_MACHINES", "flamingo")
    monkeypatch.setenv("BOB_OPENCODE_EXPECT_SEATS", "2")
    payload, code = oc.check(SimpleNamespace(chair_home="", digest_home="", dry_run=False))
    assert code == 0, payload
    assert payload["under_count_suppressed"][0]["reason"] == "seat_target=0"