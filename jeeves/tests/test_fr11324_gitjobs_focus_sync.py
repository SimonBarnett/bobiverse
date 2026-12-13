"""FR #11324: mirror digest focus.json into gitjobs.Repo on queue SQL sync."""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import gitjobs_store

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

REPO = "SimonBarnett/bobiverse"
REPO2 = "SimonBarnett/other-repo"


def test_fr11324_focus_entries_from_digest(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    (tmp_path / "focus.json").write_text(
        json.dumps(
            {
                "v": 1,
                "strict": True,
                "repos": {
                    REPO: {"priority": 1, "label": "high"},
                    "other-repo": {"priority": 9, "label": "low"},
                },
                "items": {},
            }
        ),
        encoding="utf-8",
    )
    entries, strict = gitjobs_store.focus_entries_from_digest()
    assert strict is True
    by_name = {name: meta for name, meta in entries}
    assert REPO in by_name
    assert by_name[REPO]["priority"] == 1
    assert by_name[REPO]["label"] == "high"
    assert "other-repo" in by_name or REPO2 in by_name


def test_fr11324_mssql_upsert_clears_job_focus_priority(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_GITJOBS_SERVER", "test-host")
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    (tmp_path / "focus.json").write_text(
        json.dumps({"v": 1, "repos": {REPO: {"priority": 1}}, "strict": False}),
        encoding="utf-8",
    )
    sync_focus = MagicMock()

    @contextlib.contextmanager
    def _fake_open_ctx():
        mock_conn = MagicMock()
        mock_conn.cursor.return_value.fetchone.return_value = (1,)
        yield gitjobs_store.GitjobsConn(mock_conn, "mssql")

    monkeypatch.setattr(gitjobs_store, "_sync_focus_repos_mssql", sync_focus)
    monkeypatch.setattr(gitjobs_store, "open_store", _fake_open_ctx)
    captured: list[tuple] = []

    def _cap(_conn, row):
        captured.append(row)

    monkeypatch.setattr(gitjobs_store, "_upsert_mssql", _cap)
    monkeypatch.setattr(gitjobs_store, "_delete_mssql_orphans", lambda _c, _k: 0)
    monkeypatch.setattr(gitjobs_store, "_link_job_repos_mssql", lambda _c: None)

    doc = {
        "unaccepted": [
            {
                "repo": REPO,
                "task": "FR",
                "id": "#11324",
                "focus_priority": 3,
            }
        ],
        "accepted": [],
        "done": [],
    }
    out = gitjobs_store.sync_queue_document(doc)
    assert out.get("ok") is True
    assert captured
    assert captured[0][-1] is None, "Job.FocusPriority must not mirror queue on MSSQL"
    sync_focus.assert_called_once()


def test_fr11324_sync_focus_sql_updates_repos(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    (tmp_path / "focus.json").write_text(
        json.dumps(
            {
                "v": 1,
                "strict": False,
                "repos": {REPO: {"priority": 2, "label": "high"}},
            }
        ),
        encoding="utf-8",
    )
    conn = MagicMock()
    cur = MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.return_value = (1,)
    gitjobs_store._sync_focus_repos_mssql(conn)
    assert cur.execute.call_count >= 2
    merge_sql = " ".join(str(c.args[0]) for c in cur.execute.call_args_list)
    assert "MERGE gitjobs.Repo" in merge_sql
    assert "InFocus = 0" in merge_sql
    assert "FocusPriority = NULL" in merge_sql


def test_fr11324_empty_focus_clears_all_infocus(tmp_path, monkeypatch):
    """Empty focus.json must clear every InFocus row (MRB #11331 hostile pin)."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    (tmp_path / "focus.json").write_text(
        json.dumps({"v": 1, "repos": {}, "strict": False}),
        encoding="utf-8",
    )
    conn = MagicMock()
    cur = MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.return_value = (1,)
    gitjobs_store._sync_focus_repos_mssql(conn)
    clear_sql = " ".join(str(c.args[0]) for c in cur.execute.call_args_list)
    assert "WHERE InFocus = 1" in clear_sql
    assert "NOT IN" not in clear_sql

def test_missing_focus_file_does_not_clear_infocus(tmp_path, monkeypatch):
    """Service account with no focus.json must not wipe gitjobs.Repo.InFocus."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setattr(gitjobs_store, "_focus_candidate_homes", lambda: [tmp_path])
    conn = MagicMock()
    cur = MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.return_value = (1,)
    gitjobs_store._sync_focus_repos_mssql(conn)
    sql = " ".join(str(c.args[0]) for c in cur.execute.call_args_list)
    assert "InFocus = 0" not in sql
    assert "MERGE gitjobs.Repo" not in sql


def test_work_list_strict_focus_drops_unfocused_repo(monkeypatch):
    """Strict focus on SQL hand-out must not rank unfocused repos first."""
    import gitjobs_http

    rows = [
        {
            "repo": "SimonBarnett/other-repo",
            "task": "MRB",
            "issue_id": "#9",
            "title": "other repo mrb",
            "row_state": "open",
            "depends_on": [],
            "payload": "{}",
        },
        {
            "repo": REPO,
            "task": "MRB",
            "issue_id": "#1",
            "title": "bobiverse mrb",
            "row_state": "open",
            "depends_on": [],
            "payload": "{}",
        },
    ]
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(
        gitjobs_http,
        "_focus_ranks",
        lambda *a, **k: {"simonbarnett/bobiverse": 1},
    )
    monkeypatch.setattr(gitjobs_http, "_focus_is_strict", lambda *a, **k: True)
    monkeypatch.setattr(gitjobs_http, "_held_open_keys", lambda *a, **k: (set(), set()))
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert len(out) == 1
    assert out[0]["issue_id"] == "#1"


def test_focus_falls_back_when_digest_home_has_no_file(tmp_path, monkeypatch):
    """BOB_DIGEST_HOME empty, real file on a later candidate home."""
    digest = tmp_path / "empty-digest"
    chair = tmp_path / "administrator" / ".bobiverse"
    digest.mkdir()
    chair.mkdir(parents=True)
    (chair / "focus.json").write_text(
        json.dumps(
            {
                "v": 1,
                "strict": True,
                "repos": {REPO: {"priority": 1, "label": "high"}},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    monkeypatch.setattr(
        gitjobs_store,
        "_focus_candidate_homes",
        lambda: [digest, chair],
    )
    entries, strict = gitjobs_store.focus_entries_from_digest()
    assert strict is True
    assert entries[0][0] == REPO
    assert entries[0][1]["priority"] == 1

