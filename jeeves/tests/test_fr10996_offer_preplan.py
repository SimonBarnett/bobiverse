# -*- coding: utf-8 -*-
"""FR #10996: in-memory offerable plan from JSON ingest before !bored."""
from __future__ import annotations

import json
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import offer_preplan
import registered_machines
import pytest


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    offer_preplan.clear_offer_preplan()
    registered_machines.save_registered(tmp_path, {"marchhare", "flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {
            "nick": "marchhare-35600",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "configured_model": "grok-4",
            "updated": "2026-11-30T12:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _row(repo: str, task: str, num: int, seq: int | None = None, **kw) -> dict:
    r = {
        "repo": repo,
        "task": task,
        "id": f"#{num}",
        "seq": seq if seq is not None else num + 1000,
        "ts": f"2026-11-30T10:00:{num:02d}Z",
        "line": f"{task} {repo}#{num}",
        "url": f"https://github.com/{repo}/{'pull' if task == 'MRB' else 'issues'}/{num}",
        "title": f"{task} {num}",
        "state": "open",
    }
    r.update(kw)
    return r


def _queue(home: Path, rows: list[dict]) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": rows, "accepted": [], "done": [], "workers": {}},
    )


def test_fr10996_ingest_json_builds_plan_before_bored(home: Path):
    """Fixture JSON -> memory plan; order matches focus sort (MRB < FR, lowest #)."""
    repo = "SimonBarnett/bobiverse"
    rows = [
        _row(repo, "MRB", 12, seq=1),
        _row(repo, "MRB", 5, seq=2),
        _row(repo, "FR", 9, seq=3),
        _row(repo, "FR", 3, seq=4),
    ]
    payload = {"v": 1, "unaccepted": rows, "accepted": [], "done": []}
    gitclaim.ingest_queue_json(home, payload)
    assert offer_preplan.offer_preplan_fresh(home) is False  # queue.json still empty
    _queue(home, rows)
    gitclaim.ingest_queue_json(home, payload)
    assert offer_preplan.offer_preplan_fresh(home) is True
    plan_ids = [ident for _r, _t, ident in offer_preplan.offer_preplan_order(home)]
    fi.handle_focus_cmd(home, repo)
    want = [r["id"] for r in fi.sort_unaccepted_rows(home, rows)]
    assert plan_ids == want
    assert plan_ids == ["#5", "#12", "#3", "#9"]


def test_fr10996_offer_preplan_bored_zero_budgeted_github(home: Path):
    """Fresh memory plan -> offer_focus_top makes zero budgeted GitHub calls."""
    repo = "SimonBarnett/a-search"
    rows = [_row(repo, "FR", i, seq=i + 50) for i in (9, 3, 7)]
    payload = {"v": 1, "unaccepted": rows}
    _queue(home, rows)
    fi.handle_focus_cmd(home, repo)
    gitclaim.ingest_queue_json(home, payload)
    assert offer_preplan.offer_preplan_fresh(home) is True
    calls = {"budgeted": 0, "issue_open": 0}

    def boom(*_a, **_k):
        calls["budgeted"] += 1
        raise AssertionError("budgeted GitHub must not run with fresh preplan")

    def issue_open_ok(*_a, **_k):
        calls["issue_open"] += 1
        return True

    st, job = gitclaim.offer_focus_top(
        home,
        "marchhare-35600",
        "#marchhare",
        pr_exists=boom,
        is_pull=boom,
        issue_open=issue_open_ok,
    )
    assert st == "ok" and job is not None
    assert job["id"] == "#3"
    assert calls["budgeted"] == 0


def test_fr10996_chair_jobs_ingest_on_start(home: Path, tmp_path: Path):
    import chair_health as ch

    repo = "SimonBarnett/bobiverse"
    rows = [_row(repo, "FR", 42)]
    _queue(home, rows)
    offer_preplan.clear_offer_preplan(home)
    ch.ChairJobs(
        home,
        home,
        log=lambda _s: None,
        spawn=False,
    )
    assert offer_preplan.offer_preplan_fresh(home) is True


def test_fr10996_offer_preplan_module_has_no_sql_client():
    src = (Path(__file__).resolve().parents[2] / "common" / "scripts" / "offer_preplan.py").read_text(
        encoding="utf-8"
    )
    for bad in ("pyodbc", "pymssql", "SqlClient", "sqlite3"):
        assert bad not in src


def test_fr10996_ingest_queue_json_text(home: Path):
    repo = "SimonBarnett/bobiverse"
    rows = [_row(repo, "FR", 1)]
    _queue(home, rows)
    raw = json.dumps({"unaccepted": rows})
    offer_preplan.ingest_queue_json_text(home, raw)
    assert offer_preplan.offer_preplan_fresh(home) is True