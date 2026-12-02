# -*- coding: utf-8 -*-
"""jeeves-mcp #65: chair must stamp giveup_seats on not-run NACK for unaccepted rows."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import bobreport  # noqa: E402
import gitclaim  # noqa: E402
import registered_machines  # noqa: E402
import shop_listen  # noqa: E402

REPO = "SimonBarnett/jeeves-mcp"
SEAT = "marchhare-cloud1"
OTHER = "marchhare-cloud2"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {"nick": SEAT, "state": "idle"},
        {"nick": OTHER, "state": "idle"},
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": "#35",
                    "state": "open",
                    "line": f"FR {REPO}#35",
                    "offered_to": SEAT,
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    return tmp_path


def test_not_run_nack_on_unaccepted_stamps_giveup_seat(home: Path):
    out = shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT,
        channel="#marchhare",
        body=f"NACK FR {REPO}#35 reason=not-run",
        kind="grok",
    )
    assert out.get("status") == "missing"
    assert out.get("giveup_seat_stamped") is True
    row = out.get("job") or {}
    assert SEAT.lower() in str(row.get("giveup_seats") or "").lower()
    assert not row.get("needs_human")
    st_same, _ = gitclaim.offer_focus_top(home, SEAT, "#marchhare")
    assert st_same == "empty"
    st_other, offered = gitclaim.offer_focus_top(home, OTHER, "#marchhare")
    assert st_other == "ok" and offered and offered.get("id") == "#35"


def test_giveup_on_unaccepted_records_speaker(home: Path):
    out = shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT,
        channel="#marchhare",
        body=f"GIVEUP FR {REPO}#35 reason=no_pr",
        kind="grok",
    )
    assert out.get("status") == "missing"
    assert out.get("giveup_seat_stamped") is True
    assert SEAT.lower() in str((out.get("job") or {}).get("giveup_seats") or "").lower()


def test_is_not_run_nack_reason_token():
    assert gitclaim.is_not_run_nack_reason("not-run")
    assert gitclaim.is_not_run_nack_reason("reason=not-run")
    assert not gitclaim.is_not_run_nack_reason("busy")