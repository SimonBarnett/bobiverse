"""FR #11741: non-chair idle_seats intervene plans from live /report queue rows."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402
import shop_wire_assign as sw  # noqa: E402


def _live_doc():
    return {
        "stale": False,
        "machines": {
            "flamingo": {
                "online": True,
                "workers": {},
                "worker_list": [
                    {"nick": "flamingo-cloud2", "state": "idle", "updated": "2026-12-02T03:00:00Z"},
                ],
            },
            "marchhare": {
                "online": True,
                "workers": {},
                "worker_list": [
                    {"nick": "marchhare-cloud1", "state": "idle"},
                ],
            },
        },
        "queue": {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11741",
                    "url": "https://github.com/SimonBarnett/bobiverse/issues/11741",
                    "title": "idle_with_open_work",
                    "labels": ["feature-request"],
                },
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11742",
                    "url": "https://github.com/SimonBarnett/bobiverse/issues/11742",
                    "title": "other",
                },
            ],
            "offerable_count": 2,
        },
    }


def test_check_live_report_attaches_unaccepted_rows(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    qpath = chair / "queue.json"

    import _common as common  # noqa: E402

    doc = _live_doc()
    monkeypatch.setattr(common, "fetch_live_report", lambda: doc)
    monkeypatch.setattr(
        common,
        "non_chair_overlay",
        lambda *a, **k: {"non_chair_overlay": True},
    )

    payload, code = idle_seats._check_live_report(chair, digest, qpath)
    assert code == idle_seats.EXIT_FINDING
    assert payload.get("unaccepted")
    assert len(payload["unaccepted"]) == 2
    assert ia.rows_from_report(payload) == payload["unaccepted"]
    assert payload.get("offerable_for_live_seats", 0) >= 1


def test_intervene_shop_wire_plans_from_live_report_payload(tmp_path):
    report = {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cloud2", "state": "idle"},
            {"machine": "marchhare", "nick": "marchhare-cloud1", "state": "idle"},
        ],
        "offerable_for_live_seats": 2,
        "unaccepted": _live_doc()["queue"]["unaccepted"],
    }
    outbox = tmp_path / "outbox.txt"
    payload = sw.intervene_shop_wire_from_report(
        report,
        outbox=outbox,
        dry_run=False,
        pace_s=0,
        offerable_fn=ia._offerable_fn_from_report(report),
    )
    assert payload["row_count"] == 2
    assert len(payload["planned"]) == 2
    assert payload["written_count"] == 4


def test_intervene_mute_shop_wire_uses_report_rows(tmp_path):
    chair = tmp_path / ".jeeves"
    chair.mkdir()
    trace = chair / "cmd-trace.log"
    trace.write_text("stale\n", encoding="utf-8")
    old = time.time() - 600
    import os

    os.utime(trace, (old, old))
    chair_out = tmp_path / "chair-outbox.txt"

    report = {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [{"machine": "flamingo", "nick": "flamingo-cloud2", "state": "idle"}],
        "offerable_for_live_seats": 1,
        "unaccepted": _live_doc()["queue"]["unaccepted"][:1],
        "fingerprint": idle_seats.IDLE_WITH_OPEN_WORK_FP,
    }

    payload = ia.intervene_from_report(
        report,
        outbox=chair_out,
        dry_run=True,
        pace_s=0,
        offerable_fn=ia._offerable_fn_from_report(report),
        chair_home=chair,
        prefer_shop_wire_on_mute=True,
        chair_outbox=chair_out,
        cmd_trace_mute_s=120,
    )
    assert payload["mode"] == "shop_wire"
    assert payload["row_count"] == 1
    assert len(payload["planned"]) >= 1


def test_offerable_fn_from_fleet_home(tmp_path, monkeypatch):
    fleet = tmp_path / "fleet"
    fleet.mkdir()
    import bobreport  # noqa: E402
    import registered_machines as rm  # noqa: E402

    rm.save_registered(fleet, {"flamingo", "marchhare"})
    bobreport.save_digest(fleet, bobreport.empty_digest())
    (fleet / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": _live_doc()["queue"]["unaccepted"][:1],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_HOME", str(fleet))
    import _common as common  # noqa: E402

    monkeypatch.setattr(common, "_is_ephemeral_test_home", lambda _p: False)

    seat = tmp_path / "seat"
    chair = seat / ".jeeves"
    digest = seat / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()

    fn = ia._offerable_fn_from_homes(chair, digest)
    assert fn is not None
    row = _live_doc()["queue"]["unaccepted"][0]
    assert fn(row, "flamingo-cloud2") is True