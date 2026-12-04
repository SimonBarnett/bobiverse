"""FR #10995: project SQL to JSON queue shape; bored/assign not queue.json SoT."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import gitjobs_project
import offer_preplan
import registered_machines
import pytest

REPO = "SimonBarnett/bobiverse"
_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.setenv("BOB_GITJOBS_QUEUE_SOT", "sql")
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    offer_preplan.clear_offer_preplan()
    registered_machines.save_registered(tmp_path, {"marchhare"})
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
    return tmp_path


def _row(num: int, task: str = "FR", seq: int | None = None) -> dict:
    seq = seq if seq is not None else num + 100
    return {
        "repo": REPO,
        "task": task,
        "id": f"#{num}",
        "seq": seq,
        "title": f"{task} {num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "state": "open",
        "line": f"{task} {REPO}#{num}",
    }


def test_fr10995_seed_sql_projects_queue_json_shape(home: Path):
    db = Path(home) / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _row(10995, seq=1))
    gitjobs_project.seed_sqlite_job(
        db, "unaccepted", _row(12, task="MRB", seq=2)
    )
    doc = gitjobs_project.project_queue_document()
    assert doc["v"] == 1
    assert len(doc["unaccepted"]) == 2
    ids = [r["id"] for r in doc["unaccepted"]]
    assert ids == ["#10995", "#12"]  # projection sorts by seq, then issue #
    assert all(r["repo"] == REPO for r in doc["unaccepted"])


def test_fr10995_publish_writes_projected_json(home: Path):
    db = Path(home) / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _row(7))
    gitjobs_project.publish_projected_queue(home)
    path = gitjobs_project.projected_queue_json_path(home)
    assert path.is_file()
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["unaccepted"][0]["id"] == "#7"


def test_fr10995_offer_load_for_offer_skips_queue_file(home: Path, monkeypatch):
    db = Path(home) / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _row(3, seq=1))
    stale = {
        "v": 1,
        "unaccepted": [_row(99999, seq=99)],
        "accepted": [],
        "done": [],
    }
    # FR #10994: _write_queue mirrors into SQL; write stale file only (no mirror).
    gitclaim.queue_path(home).write_text(
        json.dumps(stale, indent=2) + "\n", encoding="utf-8"
    )
    reads: list[str] = []
    real_read = gitclaim._read_queue_file

    def _track(path: Path) -> dict:
        reads.append(str(path))
        return real_read(path)

    monkeypatch.setattr(gitclaim, "_read_queue_file", _track)
    doc = gitclaim._load_queue_unlocked_for_offer(home)
    assert doc["unaccepted"][0]["id"] == "#3"
    assert reads == [], "SQL SoT loader must not open queue.json"


def test_fr10995_offer_focus_top_uses_sql_not_stale_file(home: Path):
    db = Path(home) / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _row(3, seq=1))
    gitclaim.queue_path(home).write_text(
        json.dumps(
            {"v": 1, "unaccepted": [_row(99999)], "accepted": [], "done": []},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    fi.handle_focus_cmd(home, REPO)
    st, job = gitclaim.offer_focus_top(
        home,
        "marchhare-35600",
        "#marchhare",
        issue_open=lambda *_a, **_k: True,
    )
    assert st == "ok" and job is not None
    assert job["id"] == "#3"


def test_fr10995_public_report_uses_sql_projection(home: Path):
    """Issue #13172: GET /report reads queue.json and does not project gitjobs."""
    db = Path(home) / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _row(55))
    gitclaim.queue_path(home).write_text(
        json.dumps(
            {"v": 1, "unaccepted": [_row(1)], "accepted": [], "done": []},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    q = bobreport._public_queue(home)
    assert q["unaccepted"][0]["id"] == "#1"


def test_fr10995_gitjobs_project_has_no_sql_on_offer_preplan_path():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "offer_preplan.py"
    ).read_text(encoding="utf-8")
    for bad in ("pyodbc", "pymssql", "SqlClient"):
        assert bad not in src


def test_fr10995_file_sot_unset_reads_queue_json_not_sql(home: Path, monkeypatch):
    """Legacy path: no gitjobs env -> queue.json remains SoT for offer load."""
    monkeypatch.delenv("BOB_GITJOBS_SQLITE_PATH", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.setenv("BOB_GITJOBS_QUEUE_SOT", "sql")
    assert gitjobs_project.queue_sot_from_sql() is False
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row(42)], "accepted": [], "done": []},
    )
    doc = gitclaim._load_queue_unlocked_for_offer(home)
    assert doc["unaccepted"][0]["id"] == "#42"