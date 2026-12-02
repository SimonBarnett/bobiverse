"""Failure text from a check_run delivery lands on Ci.FailLog."""
from __future__ import annotations

import sqlite3

import github_db_webhook


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)


def test_check_run_failure_stores_output_tail(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    assert github_db_webhook.apply_github_event(
        {"action": "created", "repository": {"full_name": "SimonBarnett/bobiverse"}},
        "repository",
    )["ok"]
    result = github_db_webhook.apply_github_event(
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "check_run": {
                "id": 99,
                "name": "pytest-gitclaim",
                "status": "completed",
                "conclusion": "failure",
                "head_sha": "1eb540e48ee7",
                "output": {
                    "title": "pytest-gitclaim",
                    "summary": "FAILED jeeves/tests/test_example.py::test_pin",
                },
            },
        },
        "check_run",
    )
    assert result["ok"]
    row = sqlite3.connect(db).execute(
        "SELECT Conclusion, FailLog FROM Ci WHERE ExternalId='99'"
    ).fetchone()
    assert row[0] == "failure"
    assert "test_pin" in row[1]


def test_success_leaves_fail_log_empty(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    github_db_webhook.apply_github_event(
        {"action": "created", "repository": {"full_name": "SimonBarnett/bobiverse"}},
        "repository",
    )
    github_db_webhook.apply_github_event(
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "id": 50,
                "name": "pytest-gitclaim",
                "status": "completed",
                "conclusion": "success",
                "head_sha": "abc",
                "output": {"summary": "should not store"},
            },
        },
        "workflow_run",
    )
    row = sqlite3.connect(db).execute("SELECT FailLog FROM Ci").fetchone()
    assert row[0] in (None, "")
