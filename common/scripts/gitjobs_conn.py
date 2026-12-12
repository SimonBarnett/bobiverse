#!/usr/bin/env python3
"""Fleet gitjobs MSSQL connection helpers (FR #11035).

Walrus instance ``WALRUS\\BOB`` hosts database ``git`` (schema ``gitjobs``).
Seats and services use Windows integrated security; no SQL login in repo.
"""
from __future__ import annotations

import os

try:
    import pyodbc as _pyodbc  # noqa: F401  # PyInstaller PYZ when present
except ImportError:
    _pyodbc = None  # type: ignore[misc, assignment]

# Tests monkeypatch gitjobs_conn.pyodbc; MSSQL helpers read via _pyodbc.
pyodbc = _pyodbc

DEFAULT_DATABASE = "git"
_ODBC_PREFERENCE = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "SQL Server",
)


def _default_odbc_driver() -> str:
    """First installed SQL Server ODBC driver. Driver 17 is not on every host."""
    if pyodbc is None:
        return _ODBC_PREFERENCE[1]
    installed = set(pyodbc.drivers())
    for name in _ODBC_PREFERENCE:
        if name in installed:
            return name
    return _ODBC_PREFERENCE[1]


def mssql_connection_string() -> str | None:
    direct = os.environ.get("BOB_GITJOBS_CONNECTION_STRING", "").strip()
    if direct:
        return direct
    server = os.environ.get("BOB_GITJOBS_SERVER", "").strip()
    if not server:
        return None
    database = (
        os.environ.get("BOB_GITJOBS_DATABASE", DEFAULT_DATABASE).strip()
        or DEFAULT_DATABASE
    )
    driver = os.environ.get("BOB_GITJOBS_ODBC_DRIVER", "").strip() or _default_odbc_driver()
    trust = os.environ.get("BOB_GITJOBS_TRUST_SERVER_CERTIFICATE", "yes").strip().lower()
    trust_flag = trust not in ("0", "false", "off", "no")
    parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={database}",
        "Trusted_Connection=yes",
    ]
    if trust_flag:
        parts.append("Encrypt=yes")
        parts.append("TrustServerCertificate=yes")
    return ";".join(parts) + ";"