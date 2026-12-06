# -*- coding: utf-8 -*-
"""Hostile pin for MRB #11610 / MRB #11572: ack-missing ghost hold clears on seat_open_job."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest

REPO = "SimonBarnett/bobiverse"
ME = "redqueen-cursor1"
SHOP = "#redqueen"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {"redqueen", "flamingo", "walrus"})
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["worker_list"] = [
        {"nick": ME, "state": "idle", "work": "", "updated": "2026-12-01T22:25:00Z"},
    ]
    bobreport.save_digest(tmp_path, digest)
    fi.handle_focus_cmd(tmp_path, REPO)
    return tmp_path


def _ts(ago_s: float) -> str:
    t = datetime.now(timezone.utc) - timedelta(seconds=ago_s)
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def test_mrb11610_seat_open_job_drops_ack_missing_without_queue_row(home: Path):
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    gitclaim.note_seat_hold(
        home,
        ME,
        {
            "repo": REPO,
            "task": "MRB",
            "id": "#11572",
            "offered_ts": _ts(600),
        },
        via="ack-missing",
    )
    assert gitclaim.seat_open_job(home, ME) == ""
    assert gitclaim.bored_gate(home, ME, SHOP, datetime.now(timezone.utc).timestamp()) == "ok"


def test_mrb11610_source_comment_cites_11572():
    import inspect

    src = inspect.getsource(gitclaim._seat_open_job_in)
    assert "#11572" in src or "11572" in src