# -*- coding: utf-8 -*-
"""FR #10997: higher-priority JSON reorders in-memory plan without GH resync."""
from __future__ import annotations

from pathlib import Path

import focus_ignore as fi
import gitclaim
import offer_preplan as op
import pytest


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    op.clear_plan(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _fr(repo: str, num: int, **kw) -> dict:
    row = {
        "repo": repo,
        "task": "FR",
        "id": f"#{num}",
        "seq": num + 100,
        "ts": f"2026-11-01T12:00:{num:02d}Z",
        "title": f"work {num}",
        "state": "open",
        "labels": [],
    }
    row.update(kw)
    return row


def _ids(rows: list[dict]) -> list[str]:
    return [str(r.get("id")) for r in rows]


def test_fr10997_critical_label_reorders_without_resync(home: Path, monkeypatch: pytest.MonkeyPatch):
    rows = [_fr("SimonBarnett/bobiverse", 1), _fr("SimonBarnett/bobiverse", 2)]
    doc = {"unaccepted": rows}
    op.ingest_json_queue(home, doc)
    assert _ids(op.ordered_rows(home, rows) or []) == ["#1", "#2"]

    bumped = [
        dict(rows[0]),
        dict(rows[1], labels=["priority/critical"]),
    ]
    before = op.plan_generation(home)
    op.ingest_json_queue(home, {"unaccepted": bumped}, source="json-webhook")

    planned = op.ordered_rows(home, bumped)
    assert planned is not None
    assert _ids(planned) == ["#2", "#1"]
    assert op.plan_generation(home) == before + 1

    ordered = gitclaim.ordered_unaccepted(home, bumped)
    assert _ids(ordered) == ["#2", "#1"]

    def _boom(*_a, **_k):
        raise AssertionError("GH urlopen must not run for priority JSON reorder")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    assert _ids(gitclaim.ordered_unaccepted(home, bumped)) == ["#2", "#1"]


def test_fr10997_focus_json_reorders_without_resync(home: Path):
    rows = [
        _fr("SimonBarnett/other", 10),
        _fr("SimonBarnett/bobiverse", 11),
    ]
    op.ingest_json_queue(home, {"unaccepted": rows})
    assert _ids(gitclaim.ordered_unaccepted(home, rows)) == ["#10", "#11"]

    fi.save_focus(
        home,
        {"v": 1, "strict": False, "repos": {"SimonBarnett/bobiverse": {"priority": 1}}},
    )
    op.ingest_json_queue(home, {"unaccepted": rows}, source="json-focus")
    order = _ids(gitclaim.ordered_unaccepted(home, rows))
    assert order.index("#11") < order.index("#10")


def test_fr10997_webhook_labeled_refreshes_plan(home: Path):
    rows = [_fr("SimonBarnett/bobiverse", 3), _fr("SimonBarnett/bobiverse", 4)]
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": rows, "accepted": [], "done": [], "workers": {}},
    )
    op.ingest_json_queue(home, {"unaccepted": rows})

    claim = gitclaim.GitClaim(
        event="issues",
        action="labeled",
        repo="SimonBarnett/bobiverse",
        task="FR",
        id="#4",
        line="",
        labels=["priority/critical"],
        title="work 4",
        body="",
        state="open",
    )
    gitclaim.apply_queue_event(home, claim)
    loaded = gitclaim.load_unaccepted(home)
    assert _ids(gitclaim.ordered_unaccepted(home, loaded)) == ["#4", "#3"]
    assert op.plan_generation(home) >= 2