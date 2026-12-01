# -*- coding: utf-8 -*-
"""MRB #11031: #10996 ingest_queue_json API survives #10997 priority resort."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import offer_preplan as op
import pytest


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    op.clear_offer_preplan()
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _fr(num: int, **kw) -> dict:
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": f"#{num}",
        "seq": num + 50,
        "ts": f"2026-11-30T12:00:{num:02d}Z",
        "labels": [],
    }
    row.update(kw)
    return row


def test_mrb11031_ingest_queue_json_api_resorts_on_critical(home: Path):
    rows = [_fr(1), _fr(2)]
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": rows, "accepted": [], "done": [], "workers": {}},
    )
    gitclaim.ingest_queue_json(home, {"unaccepted": rows})
    assert op.offer_preplan_fresh(home) is True
    gen_after_first = op.plan_generation(home)

    bumped = [_fr(1), _fr(2, labels=["priority/critical"])]
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": bumped, "accepted": [], "done": [], "workers": {}},
    )
    gitclaim.ingest_queue_json(home, {"unaccepted": bumped})
    assert op.plan_generation(home) == gen_after_first + 1
    ids = [str(r.get("id")) for r in gitclaim.ordered_unaccepted(home, bumped)]
    assert ids == ["#2", "#1"]