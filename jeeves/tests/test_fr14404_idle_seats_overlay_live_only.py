"""FR #14404: non-chair idle_seats must not shop-wire CLOSED rows to ghost PIDs."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import _common as common  # noqa: E402
import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402


def _live_doc():
    return {
        "stale": False,
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "chairNick": "Jeeves",
        "machines": {
            "flamingo": {
                "online": True,
                "workers": {},
                "worker_list": [
                    {"nick": "flamingo-cursor1", "state": "idle"},
                    {"nick": "flamingo-cursor2", "state": "idle"},
                ],
            },
        },
        "queue": {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "MRB",
                    "id": "#14268",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/14268",
                },
            ],
            "offerable_count": 1,
        },
    }


def test_fr14404_overlay_always_prefers_live_report_even_when_local_matches(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    (digest / "digest.json").write_text(
        json.dumps(
            {
                "machines": {
                    "flamingo": {
                        "online": True,
                        "worker_list": [{"nick": "flamingo-17068", "state": "idle"}],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    open_row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#14268",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/14268",
    }
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [open_row], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    live = _live_doc()
    monkeypatch.setattr(common, "fetch_live_report", lambda: live)
    monkeypatch.setattr(
        common,
        "non_chair_overlay",
        lambda *a, **k: {"non_chair_overlay": True, "local_queue_absent": False},
    )
    monkeypatch.setattr(common, "local_ops_stale_vs_live_report", lambda *a, **k: "")

    args = SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)
    payload, code = idle_seats.check(args)
    assert code == idle_seats.EXIT_FINDING
    assert payload.get("source") == "live_report_non_chair_overlay"
    idle_nicks = {str(s.get("nick") or "") for s in payload.get("idle_seats") or []}
    assert "flamingo-17068" not in idle_nicks
    assert "flamingo-cursor1" in idle_nicks


def test_fr14404_local_idle_absent_on_live_drops_ghost_pid():
    live = _live_doc()
    absent = common.local_idle_absent_on_live(
        ["flamingo-17068", "flamingo-cursor1"],
        live,
    )
    assert absent == {"flamingo-17068"}


def test_fr14404_local_path_filters_closed_and_ghost_with_overlay(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    (digest / "digest.json").write_text(
        json.dumps(
            {
                "machines": {
                    "flamingo": {
                        "online": True,
                        "worker_list": [
                            {"nick": "flamingo-17068", "state": "idle"},
                            {"nick": "flamingo-cursor1", "state": "idle"},
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    open_row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#14268",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/14268",
    }
    closed_row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#9403",
        "state": "closed",
    }
    (chair / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [closed_row, open_row],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    live = _live_doc()
    live["queue"] = {"unaccepted": [], "offerable_count": 0}
    monkeypatch.setattr(common, "fetch_live_report", lambda: live)
    monkeypatch.setattr(common, "live_report_is_fresh", lambda *a, **k: True)

    def _overlay(*a, **k):
        return {"non_chair_overlay": True}

    monkeypatch.setattr(common, "non_chair_overlay", _overlay)
    monkeypatch.setattr(common, "local_ops_stale_vs_live_report", lambda *a, **k: "")
    monkeypatch.setattr(idle_seats, "_live_report_unusable", lambda *a, **k: True)

    args = SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)
    payload, _code = idle_seats.check(args)
    idle_nicks = {str(s.get("nick") or "") for s in payload.get("idle_seats") or []}
    assert "flamingo-17068" not in idle_nicks
    assert payload.get("unaccepted_count") == 1


def test_fr14404_intervene_overlay_skips_closed_stale_assign(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    chair.mkdir()
    trace = chair / "cmd-trace.log"
    trace.write_text("stale\n", encoding="utf-8")
    import os

    os.utime(trace, (time.time() - 600, time.time() - 600))
    outbox = tmp_path / "outbox.txt"
    report = {
        "non_chair_overlay": True,
        "idle_seats": [{"nick": "flamingo-cursor1", "state": "idle"}],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#9403",
                "state": "closed",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/9403",
            },
        ],
    }
    payload = ia.intervene_from_report(
        report,
        outbox=outbox,
        dry_run=True,
        chair_home=chair,
        prefer_shop_wire_on_mute=True,
        chair_outbox=None,
        cmd_trace_mute_s=120,
    )
    assert payload.get("planned") == [] or len(payload.get("planned") or []) == 0


def test_mrb14407_overlay_live_only_note_contiguous():
    """Hostile pin: FR #14404 overlay note phrases must stay in idle_seats.py."""
    src = (MON / "idle_seats.py").read_text(encoding="utf-8")
    assert "FR #14338/#14404: non-chair overlay uses live /bob/v1/report seats" in src
    assert "and queue (not local Admin ~/.jeeves paint)" in src
    assert "def report_idle_shop_nicks" in (MON / "_common.py").read_text(encoding="utf-8")


def test_mrb14407_report_idle_shop_nicks_empty_when_not_fresh():
    """Hostile pin: ghost drop must not trust stale /report machines."""
    stale = {
        "stale": True,
        "ts": "2000-01-01T00:00:00Z",
        "machines": {
            "flamingo": {
                "worker_list": [{"nick": "flamingo-cursor1", "state": "idle"}],
            }
        },
    }
    assert common.report_idle_shop_nicks(stale) == set()


def test_mrb14407_absent_on_live_skips_when_live_has_no_idle_seats():
    """Hostile pin: do not drop all local idles when live /report has zero idle seats."""
    busy_live = {
        "stale": False,
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "machines": {
            "flamingo": {
                "worker_list": [{"nick": "flamingo-cursor1", "state": "doing"}],
            }
        },
    }
    assert common.report_idle_shop_nicks(busy_live) == set()
    assert common.local_idle_absent_on_live(["flamingo-17068"], busy_live) == set()