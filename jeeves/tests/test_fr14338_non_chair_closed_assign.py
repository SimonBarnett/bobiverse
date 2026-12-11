"""FR #14338: non-chair idle_seats must not shop-wire CLOSED FRs from stale local queue."""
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

import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402
import shop_wire_assign as sw  # noqa: E402


def _live_doc(*, include_closed_9403: bool = False):
    unacc = [
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "MRB",
            "id": "#14268",
            "url": "https://github.com/SimonBarnett/bobiverse/pull/14268",
        },
    ]
    if include_closed_9403:
        unacc.insert(
            0,
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#9403",
                "state": "closed",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/9403",
            },
        )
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
        "queue": {"unaccepted": unacc, "offerable_count": len(unacc)},
    }


def test_fr14338_local_queue_non_authoritative_closed_stamp():
    live = _live_doc(include_closed_9403=False)
    stale = [
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#9403",
            "state": "closed",
        },
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "MRB",
            "id": "#14268",
        },
    ]
    assert idle_seats._local_queue_non_authoritative(stale, live) is True


def test_fr14338_check_prefers_live_report_on_overlay_stale_local(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    dig_path = digest / "digest.json"
    dig_path.write_text(
        json.dumps(
            {
                "machines": {
                    "flamingo": {
                        "online": True,
                        "workers": {},
                        "worker_list": [
                            {"nick": "flamingo-cursor1", "state": "idle"},
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    stale_row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#9403",
        "state": "closed",
    }
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [stale_row], "accepted": [], "done": []}),
        encoding="utf-8",
    )

    live = _live_doc(include_closed_9403=False)
    import _common as common  # noqa: E402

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
    assert payload.get("source", "").startswith("live_report")
    assert payload.get("unaccepted")
    assert all(str(r.get("id")).lstrip("#") != "9403" for r in payload["unaccepted"])


def test_fr14338_filter_closed_assign_rows():
    rows = [
        {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#9403", "state": "closed"},
        {"repo": "SimonBarnett/bobiverse", "task": "MRB", "id": "#14268"},
    ]
    kept = ia.filter_closed_assign_rows(rows)
    assert len(kept) == 1
    assert kept[0]["id"] == "#14268"


def test_fr14338_shop_wire_cursor_channel():
    shop, _announce = sw.shop_wire_lines(
        nick="flamingo-cursor1",
        repo="SimonBarnett/bobiverse",
        task="MRB",
        num="14268",
        url="https://github.com/SimonBarnett/bobiverse/pull/14268",
    )
    assert shop.startswith("PRIVMSG #flamingo :")
    assert "#flamingo-cursor" not in shop


def test_fr14338_intervene_skips_closed_stale_local(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    chair.mkdir()
    trace = chair / "cmd-trace.log"
    trace.write_text("stale\n", encoding="utf-8")
    old = time.time() - 600
    import os

    os.utime(trace, (old, old))
    outbox = tmp_path / "outbox.txt"

    report = {
        "non_chair_overlay": True,
        "idle_seats": [{"nick": "flamingo-cursor1", "state": "idle"}],
        "offerable_for_live_seats": 1,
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
        pace_s=0,
        chair_home=chair,
        prefer_shop_wire_on_mute=True,
        chair_outbox=outbox,
        cmd_trace_mute_s=120,
    )
    assert payload.get("planned") == [] or len(payload.get("planned") or []) == 0