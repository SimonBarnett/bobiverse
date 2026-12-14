#!/usr/bin/env python3
"""Airc Priority snapshot tables in the walrus git database (FR #14731)."""
from __future__ import annotations

import hashlib
import sqlite3
from typing import Any

import gitjobs_store

AIRC_PREFIX = "/bob/v1/airc/"

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS airc_installation (
    url TEXT NOT NULL PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS airc_exec (
    installation_url TEXT NOT NULL,
    exec INTEGER NOT NULL,
    ename TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    tname TEXT NOT NULL DEFAULT '',
    snapshot_at TEXT NOT NULL,
    taken_by TEXT NOT NULL,
    PRIMARY KEY (installation_url, exec)
);
CREATE TABLE IF NOT EXISTS airc_columns (
    installation_url TEXT NOT NULL,
    exec INTEGER NOT NULL,
    column_id INTEGER NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    snapshot_at TEXT NOT NULL,
    taken_by TEXT NOT NULL,
    PRIMARY KEY (installation_url, exec, column_id)
);
CREATE TABLE IF NOT EXISTS airc_triggers (
    installation_url TEXT NOT NULL,
    form INTEGER NOT NULL,
    trig INTEGER NOT NULL,
    textline INTEGER NOT NULL,
    trigname TEXT NOT NULL DEFAULT '',
    incform INTEGER NOT NULL DEFAULT 0,
    trigger_code_id TEXT NOT NULL DEFAULT '',
    snapshot_at TEXT NOT NULL,
    taken_by TEXT NOT NULL,
    PRIMARY KEY (installation_url, form, trig, textline)
);
CREATE TABLE IF NOT EXISTS airc_trigger_code (
    trigger_code_id TEXT NOT NULL PRIMARY KEY,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS airc_formlinks (
    installation_url TEXT NOT NULL,
    form INTEGER NOT NULL,
    linkno INTEGER NOT NULL,
    exec_link INTEGER NOT NULL DEFAULT 0,
    snapshot_at TEXT NOT NULL,
    taken_by TEXT NOT NULL,
    PRIMARY KEY (installation_url, form, linkno)
);
CREATE TABLE IF NOT EXISTS airc_steps (
    installation_url TEXT NOT NULL,
    exec INTEGER NOT NULL,
    step INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    snapshot_at TEXT NOT NULL,
    taken_by TEXT NOT NULL,
    PRIMARY KEY (installation_url, exec, step)
);
"""


def ensure_sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SQLITE_DDL)


def open_airc_store():
    """Reuse gitjobs sqlite/mssql connection; ensure airc sqlite tables."""
    cm = gitjobs_store.open_store()
    return _AircStoreCtx(cm)


class _AircStoreCtx:
    def __init__(self, inner):
        self._inner = inner

    def __enter__(self):
        self._cm = self._inner.__enter__()
        if self._cm is not None and self._cm.backend == "sqlite":
            ensure_sqlite_schema(self._cm.raw)
        return self._cm

    def __exit__(self, *exc):
        return self._inner.__exit__(*exc)


def _tbl(backend: str, name: str) -> str:
    if backend == "mssql":
        return f"airc.{name}"
    return f"airc_{name}"


def upsert_installation(conn, backend: str, url: str) -> None:
    table = _tbl(backend, "installation")
    if backend == "mssql":
        conn.execute(
            f"MERGE {table} AS t USING (SELECT ? AS url) AS s "
            f"ON t.url = s.url WHEN NOT MATCHED THEN INSERT (url) VALUES (s.url);",
            (url,),
        )
    else:
        conn.execute(f"INSERT OR IGNORE INTO {table} (url) VALUES (?)", (url,))


def upsert_trigger_code(conn, backend: str, trigger_code_id: str, body: str) -> None:
    table = _tbl(backend, "trigger_code")
    tid = str(trigger_code_id or "").strip()[:64]
    if not tid:
        return
    text = str(body or "")
    if backend == "mssql":
        conn.execute(
            f"MERGE {table} AS t USING (SELECT ? AS id, ? AS body) AS s "
            f"ON t.trigger_code_id = s.id "
            f"WHEN MATCHED THEN UPDATE SET body = s.body "
            f"WHEN NOT MATCHED THEN INSERT (trigger_code_id, body) VALUES (s.id, s.body);",
            (tid, text),
        )
    else:
        conn.execute(
            f"INSERT INTO {table} (trigger_code_id, body) VALUES (?, ?) "
            f"ON CONFLICT(trigger_code_id) DO UPDATE SET body=excluded.body",
            (tid, text),
        )


def trigger_code_hash(body: str) -> str:
    return hashlib.sha256((body or "").encode("utf-8")).hexdigest()[:16]


def upsert_exec_row(conn, backend: str, row: dict[str, Any]) -> None:
    table = _tbl(backend, "exec")
    args = (
        row["installation_url"],
        int(row["exec"]),
        str(row.get("ename") or ""),
        str(row.get("type") or ""),
        str(row.get("title") or ""),
        str(row.get("tname") or ""),
        row["snapshot_at"],
        row["taken_by"],
    )
    if backend == "mssql":
        conn.execute(
            f"MERGE {table} AS t USING (SELECT ? iu, ? ex) AS s "
            f"ON t.installation_url = s.iu AND t.exec = s.ex "
            f"WHEN MATCHED THEN UPDATE SET "
            f"ename=?, type=?, title=?, tname=?, snapshot_at=?, taken_by=? "
            f"WHEN NOT MATCHED THEN INSERT "
            f"(installation_url, exec, ename, type, title, tname, snapshot_at, taken_by) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
            (
                args[0],
                args[1],
                *args[2:],
                *args,
            ),
        )
    else:
        conn.execute(
            f"INSERT INTO {table} "
            f"(installation_url, exec, ename, type, title, tname, snapshot_at, taken_by) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            f"ON CONFLICT(installation_url, exec) DO UPDATE SET "
            f"ename=excluded.ename, type=excluded.type, title=excluded.title, "
            f"tname=excluded.tname, snapshot_at=excluded.snapshot_at, taken_by=excluded.taken_by",
            args,
        )


def insert_columns_row(conn, backend: str, row: dict[str, Any]) -> None:
    table = _tbl(backend, "columns")
    args = (
        row["installation_url"],
        int(row["exec"]),
        int(row.get("column_id") or row.get("column") or 0),
        str(row.get("name") or row.get("colname") or ""),
        row["snapshot_at"],
        row["taken_by"],
    )
    sql = (
        f"INSERT INTO {table} "
        f"(installation_url, exec, column_id, name, snapshot_at, taken_by) "
        f"VALUES (?, ?, ?, ?, ?, ?)"
    )
    if backend == "sqlite":
        sql += (
            " ON CONFLICT(installation_url, exec, column_id) DO UPDATE SET "
            "name=excluded.name, snapshot_at=excluded.snapshot_at, taken_by=excluded.taken_by"
        )
    conn.execute(sql, args)


def insert_triggers_row(conn, backend: str, row: dict[str, Any]) -> None:
    table = _tbl(backend, "triggers")
    args = (
        row["installation_url"],
        int(row["form"]),
        int(row["trig"]),
        int(row.get("textline") or 0),
        str(row.get("trigname") or ""),
        int(row.get("incform") or 0),
        str(row.get("trigger_code_id") or ""),
        row["snapshot_at"],
        row["taken_by"],
    )
    sql = (
        f"INSERT INTO {table} "
        f"(installation_url, form, trig, textline, trigname, incform, trigger_code_id, "
        f"snapshot_at, taken_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )
    if backend == "sqlite":
        sql += (
            " ON CONFLICT(installation_url, form, trig, textline) DO UPDATE SET "
            "trigname=excluded.trigname, incform=excluded.incform, "
            "trigger_code_id=excluded.trigger_code_id, snapshot_at=excluded.snapshot_at, "
            "taken_by=excluded.taken_by"
        )
    conn.execute(sql, args)


def insert_formlinks_row(conn, backend: str, row: dict[str, Any]) -> None:
    table = _tbl(backend, "formlinks")
    args = (
        row["installation_url"],
        int(row["form"]),
        int(row.get("linkno") or row.get("link") or 0),
        int(row.get("exec_link") or row.get("exec") or 0),
        row["snapshot_at"],
        row["taken_by"],
    )
    sql = (
        f"INSERT INTO {table} "
        f"(installation_url, form, linkno, exec_link, snapshot_at, taken_by) "
        f"VALUES (?, ?, ?, ?, ?, ?)"
    )
    if backend == "sqlite":
        sql += (
            " ON CONFLICT(installation_url, form, linkno) DO UPDATE SET "
            "exec_link=excluded.exec_link, snapshot_at=excluded.snapshot_at, "
            "taken_by=excluded.taken_by"
        )
    conn.execute(sql, args)


def insert_steps_row(conn, backend: str, row: dict[str, Any]) -> None:
    table = _tbl(backend, "steps")
    args = (
        row["installation_url"],
        int(row["exec"]),
        int(row["step"]),
        str(row.get("title") or ""),
        row["snapshot_at"],
        row["taken_by"],
    )
    sql = (
        f"INSERT INTO {table} "
        f"(installation_url, exec, step, title, snapshot_at, taken_by) VALUES (?, ?, ?, ?, ?, ?)"
    )
    if backend == "sqlite":
        sql += (
            " ON CONFLICT(installation_url, exec, step) DO UPDATE SET "
            "title=excluded.title, snapshot_at=excluded.snapshot_at, taken_by=excluded.taken_by"
        )
    conn.execute(sql, args)