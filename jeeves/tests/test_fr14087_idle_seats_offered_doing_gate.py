"""FR #14087: do not treat rows as offerable when offered_to seat is doing that id."""
from __future__ import annotations

import sys
import time
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402


def _machines_doing_mrb():
    return {
        "flamingo": {
            "online": True,
            "worker_list": [
                {
                    "nick": "flamingo-cursor1",
                    "state": "doing",
                    "working_on": "MRB SimonBarnett/bobiverse#14082",
                },
            ],
        },
        "marchhare": {
            "online": True,
            "worker_list": [
                {
                    "nick": "marchhare-cursor2",
                    "state": "doing",
                    "working_on": "MRB SimonBarnett/bobiverse#14084",
                },
            ],
        },
        "redqueen": {
            "online": True,
            "worker_list": [
                {"nick": "redqueen-cursor1", "state": "idle"},
                {"nick": "redqueen-cursor2", "state": "idle"},
            ],
        },
    }


def _idle_seats():
    return [
        {"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"},
        {"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"},
    ]


def test_fr14087_row_blocked_when_offered_seat_doing():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#14082",
        "offered_to": "flamingo-cursor1",
        "offered_ts": "2020-01-01T00:00:00Z",
    }
    assert idle_seats.row_blocked_by_offered_doing_seat(_machines_doing_mrb(), row)


def test_fr14087_empty_offered_to_not_blocked():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#14069",
        "offered_to": "",
    }
    assert not idle_seats.row_blocked_by_offered_doing_seat(_machines_doing_mrb(), row)


def test_fr14087_estimate_offerable_skips_offered_doing_rows():
    machines = _machines_doing_mrb()
    rows = [
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "MRB",
            "id": "#14082",
            "offered_to": "flamingo-cursor1",
            "offered_ts": "2020-01-01T00:00:00Z",
        },
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#14069",
        },
    ]
    n = idle_seats.estimate_offerable_from_report(
        rows, _idle_seats(), time.time(), machines=machines
    )
    assert n == 1


def test_fr14087_intervene_does_not_assign_offered_doing_mrb():
    machines = _machines_doing_mrb()
    report = {
        "source": "live_report",
        "machines": machines,
        "idle_seats": _idle_seats(),
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#14082",
                "offered_to": "flamingo-cursor1",
                "offered_ts": "2020-01-01T00:00:00Z",
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#14069",
            },
        ],
    }
    offerable_fn = ia._offerable_fn_from_report(report)
    planned = ia.plan_assigns(
        report["idle_seats"],
        report["unaccepted"],
        offerable_fn=offerable_fn,
        max_assigns=4,
    )
    ids = {p["id"] for p in planned}
    assert "14082" not in ids
    assert "14069" in ids