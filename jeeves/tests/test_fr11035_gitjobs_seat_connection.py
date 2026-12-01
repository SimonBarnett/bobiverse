"""FR #11035: walrus WALRUS\\BOB git DB seat connection (Windows auth)."""
from __future__ import annotations

from pathlib import Path

import gitjobs_conn
from repo_layout import REPO

CONN_DOC = REPO / "jeeves" / "docs" / "gitjobs-connection.md"


def test_fr11035_default_database_is_git_not_gitjobs():
    assert gitjobs_conn.DEFAULT_DATABASE == "git"


def test_fr11035_mssql_connection_includes_trust_server_certificate(monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.setenv("BOB_GITJOBS_SERVER", r"walrus\BOB")
    cs = gitjobs_conn.mssql_connection_string()
    assert cs is not None
    assert "DATABASE=git;" in cs
    assert "TrustServerCertificate=yes" in cs
    assert "Trusted_Connection=yes" in cs
    assert "PASSWORD" not in cs.upper()


def test_fr11035_direct_port_server_form(monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.setenv("BOB_GITJOBS_SERVER", "walrus,14333")
    cs = gitjobs_conn.mssql_connection_string()
    assert cs is not None
    assert "SERVER=walrus,14333;" in cs


def test_fr11035_connection_doc_walrus_bob_windows_auth():
    assert CONN_DOC.is_file()
    text = CONN_DOC.read_text(encoding="utf-8")
    assert "walrus\\BOB" in text or r"walrus\BOB" in text
    assert "14333" in text
    assert "TrustServerCertificate" in text
    assert "Integrated Security" in text or "Windows integrated" in text.lower()
    assert "database name is **`git`**" in text.lower()
    assert "machine account" in text.lower()
    assert "MARCHHARE$" in text
    assert "password" not in text.lower() or "never" in text.lower() or "no sql login" in text.lower()


def test_fr11035_store_and_project_share_conn_helper():
    import gitjobs_project
    import gitjobs_store

    assert gitjobs_store.mssql_connection_string is gitjobs_conn.mssql_connection_string
    assert gitjobs_project.mssql_connection_string is gitjobs_conn.mssql_connection_string


def test_fr11035_trust_server_certificate_can_disable(monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.setenv("BOB_GITJOBS_SERVER", r"walrus\BOB")
    monkeypatch.setenv("BOB_GITJOBS_TRUST_SERVER_CERTIFICATE", "off")
    cs = gitjobs_conn.mssql_connection_string()
    assert cs is not None
    assert "TrustServerCertificate" not in cs
    assert "Encrypt=yes" not in cs