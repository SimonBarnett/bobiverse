"""FR #10993: walrus gitjobs schema + connection doc (no pin)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from repo_layout import REPO

from gitjobs_migrate import (
    GITJOBS_SCHEMA_VERSION,
    dry_run_migrate,
    migration_files,
    split_tsql_batches,
    validate_migration_sql,
)

SQL = REPO / "jeeves" / "sql" / "gitjobs" / "001_schema.sql"
CONN_DOC = REPO / "jeeves" / "docs" / "gitjobs-connection.md"
MIGRATE = REPO / "common" / "scripts" / "gitjobs_migrate.py"
ISSUE_FR1 = REPO / "jeeves" / "docs" / "feature-request-jeeves-sql-gitjobs-fr-1-2026-11-30.md"


def test_fr10993_migration_sql_present_and_valid():
    assert SQL.is_file()
    text = SQL.read_text(encoding="utf-8")
    assert validate_migration_sql(text) == []
    batches = split_tsql_batches(text)
    assert len(batches) >= 4
    for bucket in ("unaccepted", "accepted", "done"):
        assert bucket in text


def test_fr10993_dry_run_migrate_ok():
    result = dry_run_migrate(REPO)
    assert result["ok"], result.get("errors")
    assert result["schema_version"] == GITJOBS_SCHEMA_VERSION
    assert "001_schema.sql" in result["files"]


def test_fr10993_migrate_cli_dry_run():
    r = subprocess.run(
        [sys.executable, str(MIGRATE), "--dry-run"],
        cwd=str(REPO / "common" / "scripts"),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "OK gitjobs migrate dry-run" in r.stdout


def test_fr10993_connection_doc_fleet_readable_unpinned():
    assert CONN_DOC.is_file()
    text = CONN_DOC.read_text(encoding="utf-8")
    assert "BOB_GITJOBS_SERVER" in text
    assert "BOB_GITJOBS_DATABASE" in text
    assert "`git`" in text
    assert "14333" in text
    assert "BOB_GITJOBS_CONNECTION_STRING" in text
    assert "json-only" in text.lower()
    assert "needs-walrus" in text
    assert "require_machine" in text
    assert "password" not in text.lower() or "never" in text.lower()


def test_fr10993_fr1_doc_cast_iron_no_pin():
    assert ISSUE_FR1.is_file()
    body = ISSUE_FR1.read_text(encoding="utf-8")
    assert "No require_machine pin" in body or "no pin" in body.lower()
    assert "needs-walrus" in body


def test_fr10993_migration_dir_lists_sql_only():
    files = migration_files(REPO)
    assert files and all(p.suffix.lower() == ".sql" for p in files)