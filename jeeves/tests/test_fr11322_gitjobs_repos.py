"""MRB #11322: gitjobs.Repo parent, RepoId link, ODBC driver preference.

Schema head is owned by ``GITJOBS_SCHEMA_VERSION`` (extended through #11353).
"""
from __future__ import annotations

import sys
from pathlib import Path

from gitjobs_migrate import GITJOBS_SCHEMA_VERSION, dry_run_migrate, migration_files
from repo_layout import REPO

import gitjobs_conn
import gitjobs_store

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

REPO_SQL = REPO / "jeeves" / "sql" / "gitjobs" / "005_repos.sql"
SKILL = REPO / ".grok" / "skills" / "bobiverse-gitjobs" / "SKILL.md"


def test_fr11322_schema_version_tracks_migrations():
    # Numeric prefix on the head migration must match GITJOBS_SCHEMA_VERSION.
    head = migration_files(REPO)[-1].name.split("_", 1)[0]
    assert int(head) == GITJOBS_SCHEMA_VERSION


def test_fr11322_repos_migration_sql_present():
    assert REPO_SQL.is_file()
    text = REPO_SQL.read_text(encoding="utf-8")
    assert "gitjobs.Repo" in text
    assert "FK_gitjobs_Job_Repo" in text
    assert "Version = 5" in text or "Version=5" in text.replace(" ", "")


def test_fr11322_dry_run_includes_repos_migration():
    result = dry_run_migrate(REPO)
    assert result["ok"], result.get("errors")
    assert result["schema_version"] == GITJOBS_SCHEMA_VERSION
    assert "005_repos.sql" in result["files"]
    assert "013_jira.sql" in result["files"]
    assert migration_files(REPO)[-1].name == "018_agent_weight.sql"


def test_fr11322_gitjobs_skill_pins_repo_parent_and_focus():
    assert SKILL.is_file()
    text = SKILL.read_text(encoding="utf-8")
    assert "bobiverse-gitjobs" in text
    assert "gitjobs.Repo" in text
    assert "InFocus" in text
    assert "BOB_GITJOBS_SERVER" in text
    assert "Do not store focus as a job" in text


def test_fr11322_default_odbc_driver_prefers_first_installed(monkeypatch):
    """Patch ``_pyodbc``; ``gitjobs_conn`` no longer exposes a ``pyodbc`` attribute."""
    class _FakePyodbc:
        @staticmethod
        def drivers():
            return ["SQL Server", "ODBC Driver 18 for SQL Server"]

    monkeypatch.setattr(gitjobs_conn, "_pyodbc", _FakePyodbc())
    assert gitjobs_conn._default_odbc_driver() == "ODBC Driver 18 for SQL Server"


def test_fr11322_sync_queue_document_links_repos_on_mssql_backend():
    store_src = (REPO / "common" / "scripts" / "gitjobs_store.py").read_text(encoding="utf-8")
    assert "_link_job_repos_mssql" in store_src
    assert "if backend == \"mssql\":" in store_src
    assert "_link_job_repos_mssql(raw)" in store_src