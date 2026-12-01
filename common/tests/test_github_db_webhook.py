"""POST /bob/v1/github writes gitjobs and does not touch the Jeeves queue."""
from __future__ import annotations

import json
import sqlite3

import bobcallback
import github_db_webhook


def _post(home, payload, event="issues"):
    return bobcallback.handle_request(
        "POST",
        "/bob/v1/github",
        {"Content-Type": "application/json", "X-GitHub-Event": event},
        json.dumps(payload).encode(),
        "127.0.0.1",
        home,
        {"127.0.0.1"},
    )


def test_issue_open_creates_repo_and_job(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    code, body = _post(
        tmp_path,
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "issue": {"number": 7, "title": "Wire hook", "state": "open", "html_url": "https://example/7"},
        },
    )
    assert code == 200, body
    doc = json.loads(body)
    assert doc["bucket"] == "unaccepted"
    assert doc["task"] == "FR"
    conn = sqlite3.connect(db)
    repo = conn.execute("SELECT Name FROM Repo").fetchone()
    job = conn.execute(
        "SELECT Bucket, Task, IssueId, Title, RepoId FROM Job"
    ).fetchone()
    assert repo[0] == "SimonBarnett/example"
    assert job[0] == "unaccepted"
    assert job[1] == "FR"
    assert job[2] == "#7"
    assert job[3] == "Wire hook"
    assert job[4] == 1


def test_closed_issue_moves_to_done(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    payload = {
        "action": "opened",
        "repository": {"full_name": "SimonBarnett/example"},
        "issue": {"number": 7, "title": "Wire hook", "state": "open"},
    }
    assert _post(tmp_path, payload)[0] == 200
    payload["action"] = "closed"
    payload["issue"]["state"] = "closed"
    code, body = _post(tmp_path, payload)
    assert code == 200
    assert json.loads(body)["bucket"] == "done"
    conn = sqlite3.connect(db)
    buckets = [row[0] for row in conn.execute("SELECT Bucket FROM Job").fetchall()]
    assert buckets == ["done"]


def test_pull_request_is_mrb(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "git.sqlite"))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    code, body = _post(
        tmp_path,
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "pull_request": {"number": 3, "title": "Add route", "state": "open"},
        },
        event="pull_request",
    )
    assert code == 200
    assert json.loads(body)["task"] == "MRB"


def test_repository_rename(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    assert _post(
        tmp_path,
        {"action": "created", "repository": {"full_name": "SimonBarnett/old"}},
        event="repository",
    )[0] == 200
    code, _body = _post(
        tmp_path,
        {
            "action": "renamed",
            "repository": {"full_name": "SimonBarnett/new"},
            "changes": {"repository": {"name": {"from": "old"}}},
        },
        event="repository",
    )
    assert code == 200
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT Name FROM Repo").fetchone()[0] == "SimonBarnett/new"


def test_unconfigured_is_503(tmp_path, monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_SQLITE_PATH", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    code, body = _post(
        tmp_path,
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "issue": {"number": 1, "title": "x", "state": "open"},
        },
    )
    assert code == 503
    assert json.loads(body)["error"] == "gitjobs_unconfigured"


def test_module_does_not_import_jeeves_queue():
    text = open(github_db_webhook.__file__, encoding="utf-8").read()
    assert "bobreport" not in text
    assert "gitclaim" not in text
    assert "ticket_closure" not in text
