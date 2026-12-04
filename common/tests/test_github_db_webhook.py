"""POST /bob/v1/git writes gitjobs. Repo hooks already use that path."""
from __future__ import annotations

import json
import sqlite3

import bobcallback
import github_db_webhook


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)


def _post(home, payload, event="issues"):
    return bobcallback.handle_request(
        "POST",
        "/bob/v1/git",
        {"Content-Type": "application/json", "X-GitHub-Event": event},
        json.dumps(payload).encode(),
        "127.0.0.1",
        home,
        {"127.0.0.1"},
    )


def test_issue_open_creates_repo_and_job(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    code, body = _post(
        tmp_path,
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "issue": {"number": 7, "title": "Wire hook", "state": "open", "html_url": "https://example/7"},
        },
    )
    assert code == 204, body
    conn = sqlite3.connect(db)
    repo = conn.execute("SELECT Name FROM Repo").fetchone()
    job = conn.execute(
        "SELECT Bucket, Task, IssueId, Title, RepoId FROM Job"
    ).fetchone()
    assert repo[0] == "SimonBarnett/example"
    assert job == ("unaccepted", "FR", "#7", "Wire hook", 1)


def test_issue_reaches_db_when_chair_raises(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)

    def _boom(home, event, payload):
        raise RuntimeError("chair down")

    monkeypatch.setattr(bobcallback.bobreport, "apply_git_webhook", _boom)
    code, body = _post(
        tmp_path,
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "pull_request": {"number": 4, "title": "Now", "state": "open"},
        },
        event="pull_request",
    )
    assert code == 503
    conn = sqlite3.connect(db)
    job = conn.execute("SELECT Bucket, Task, IssueId, Title FROM Job").fetchone()
    assert job == ("unaccepted", "MRB", "#4", "Now")


def test_closed_issue_moves_to_done(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    payload = {
        "action": "opened",
        "repository": {"full_name": "SimonBarnett/example"},
        "issue": {"number": 7, "title": "Wire hook", "state": "open"},
    }
    assert github_db_webhook.apply_github_event(payload, "issues")["bucket"] == "unaccepted"
    payload["action"] = "closed"
    payload["issue"]["state"] = "closed"
    result = github_db_webhook.apply_github_event(payload, "issues")
    assert result["bucket"] == "done"
    conn = sqlite3.connect(db)
    buckets = [row[0] for row in conn.execute("SELECT Bucket FROM Job").fetchall()]
    assert buckets == ["done"]


def test_pull_request_is_mrb(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path / "git.sqlite")
    result = github_db_webhook.apply_github_event(
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/example"},
            "pull_request": {"number": 3, "title": "Add route", "state": "open"},
        },
        "pull_request",
    )
    assert result["task"] == "MRB"


def test_repository_rename(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    assert github_db_webhook.apply_github_event(
        {"action": "created", "repository": {"full_name": "SimonBarnett/old"}},
        "repository",
    )["ok"]
    assert github_db_webhook.apply_github_event(
        {
            "action": "renamed",
            "repository": {"full_name": "SimonBarnett/new"},
            "changes": {"repository": {"name": {"from": "old"}}},
        },
        "repository",
    )["ok"]
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT Name FROM Repo").fetchone()[0] == "SimonBarnett/new"


def test_repository_event_on_git_path_writes_repo(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    code, body = _post(
        tmp_path,
        {"action": "created", "repository": {"full_name": "SimonBarnett/example"}},
        event="repository",
    )
    assert code == 204, body
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT Name FROM Repo").fetchone()[0] == "SimonBarnett/example"


def test_workflow_run_upserts_ci_row(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    payload = {
        "action": "completed",
        "repository": {"full_name": "SimonBarnett/bobiverse"},
        "workflow_run": {
            "id": 46716234115,
            "name": "build-bob-ear",
            "status": "completed",
            "conclusion": "success",
            "head_sha": "baf3bbe024dc24b2e3ec6618ad4d8a305efaa864",
            "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/46716234115",
        },
    }
    assert github_db_webhook.apply_github_event(payload, "workflow_run")["ci"] == "inserted"
    payload["workflow_run"]["conclusion"] = "failure"
    assert github_db_webhook.apply_github_event(payload, "workflow_run")["ci"] == "updated"
    github_db_webhook.apply_github_event(
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "check_run": {
                "id": 99,
                "name": "build-bob-ear",
                "status": "completed",
                "conclusion": "success",
                "head_sha": "baf3bbe0",
            },
        },
        "check_run",
    )
    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT Source, ExternalId, Conclusion FROM Ci ORDER BY Source"
    ).fetchall()
    assert rows == [("check_run", "99", "success"), ("workflow_run", "46716234115", "failure")]


def test_unconfigured_git_hook_stays_204(tmp_path, monkeypatch):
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
    assert code == 204, body


def test_module_does_not_import_jeeves_queue():
    text = open(github_db_webhook.__file__, encoding="utf-8").read()
    assert "bobreport" not in text
    assert "gitclaim" not in text
    assert "ticket_closure" not in text
