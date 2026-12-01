"""CI rows link to catalog builds, and a running build blocks offers."""
from __future__ import annotations

import sqlite3

import ci_offer_gate
import gitclaim
import github_db_webhook


def _env(monkeypatch, db):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)


def test_workflow_run_links_catalog_build(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    assert github_db_webhook.apply_github_event(
        {"action": "created", "repository": {"full_name": "SimonBarnett/bobiverse"}},
        "repository",
    )["ok"]
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO Build (RepoId, Name, Yml, OutputName, InstallTarget, DepJson, SortOrder) "
        "VALUES (1, 'build-bob-ear', '.github/workflows/build-bob-ear.yml', 'bob-ear.exe', 'scripts', '[]', 0)"
    )
    conn.commit()
    result = github_db_webhook.apply_github_event(
        {
            "action": "requested",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "id": 50,
                "name": "build-bob-ear",
                "path": ".github/workflows/build-bob-ear.yml",
                "status": "in_progress",
                "head_sha": "abc",
            },
        },
        "workflow_run",
    )
    assert result["build_id"] == 1
    conn.execute("DELETE FROM Ci")
    conn.execute(
        "UPDATE Build SET Name='Bobiverse fleet MSI', Yml='SimonBarnett/bobiverse:.bobiverse/build.yml'"
    )
    conn.commit()
    catalog = github_db_webhook.apply_github_event(
        {
            "action": "requested",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "id": 51,
                "name": "build-bob-ear",
                "status": "in_progress",
                "head_sha": "def",
            },
        },
        "workflow_run",
    )
    assert catalog["build_id"] == 1
    row = sqlite3.connect(db).execute("SELECT BuildId, Status FROM Ci").fetchone()
    assert row == (1, "in_progress")


def test_running_ci_is_not_offerable(tmp_path, monkeypatch):
    db = tmp_path / "git.sqlite"
    _env(monkeypatch, db)
    github_db_webhook.apply_github_event(
        {"action": "created", "repository": {"full_name": "SimonBarnett/bobiverse"}},
        "repository",
    )
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO Build (RepoId, Name, Yml, OutputName, InstallTarget, DepJson, SortOrder) "
        "VALUES (1, 'build-bob-ear', '.github/workflows/build-bob-ear.yml', 'bob-ear.exe', 'scripts', '[]', 0)"
    )
    conn.execute(
        "INSERT INTO Ci (RepoId, Source, ExternalId, Name, Status, Conclusion, HeadSha, HtmlUrl, "
        "WorkflowPath, BuildId, UpdatedAtUtc) VALUES (1, 'workflow_run', '50', 'build-bob-ear', "
        "'in_progress', '', 'abc', '', '.github/workflows/build-bob-ear.yml', 1, '2026-12-01T00:00:00Z')"
    )
    conn.commit()
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "state": "open",
        "event": "issues",
        "url": "https://github.com/SimonBarnett/bobiverse/issues/7",
        "title": "Add a gate",
    }
    assert ci_offer_gate.ci_reset_reason(row) == "ci_in_progress"
    assert gitclaim.fr_row_offerable(row) is False
    conn.execute("UPDATE Ci SET Status='completed', Conclusion='success'")
    conn.commit()
    assert ci_offer_gate.ci_reset_reason(row) is None
    assert gitclaim.fr_row_offerable(row) is True
