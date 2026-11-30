#!/usr/bin/env python3
"""Project walrus gitjobs SQL into queue-shaped JSON (FR #10995).

BobCallback / hourly refresh write SQL (FR #10994). This module publishes the JSON
report/queue shape for Jeeves. The ircJeeves offer path reads projected JSON only
when ``BOB_GITJOBS_QUEUE_SOT=sql``; it never opens a SQL client on !bored / !assign.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

_BUCKETS = ("unaccepted", "accepted", "done")
_PAYLOAD_KEYS = (
    "line",
    "body",
    "labels",
    "event",
    "action",
    "require_machine",
    "refs",
    "giveup_ts",
    "offer_ts",
    "offered_to",
    "offered_ts",
    "offered_channel",
    "offered_via",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def sqlite_path() -> Path | None:
    raw = os.environ.get("BOB_GITJOBS_SQLITE_PATH", "").strip()
    if not raw:
        return None
    return Path(raw)


def mssql_connection_string() -> str | None:
    direct = os.environ.get("BOB_GITJOBS_CONNECTION_STRING", "").strip()
    if direct:
        return direct
    server = os.environ.get("BOB_GITJOBS_SERVER", "").strip()
    if not server:
        return None
    database = os.environ.get("BOB_GITJOBS_DATABASE", "gitjobs").strip() or "gitjobs"
    driver = os.environ.get(
        "BOB_GITJOBS_ODBC_DRIVER", "ODBC Driver 17 for SQL Server"
    ).strip()
    return (
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;"
    )


def writers_configured() -> bool:
    return sqlite_path() is not None or mssql_connection_string() is not None


def queue_sot_from_sql() -> bool:
    """True when offer/report reads use SQL projection, not queue.json file SoT."""
    if not writers_configured():
        return False
    mode = os.environ.get("BOB_GITJOBS_QUEUE_SOT", "sql").strip().lower()
    return mode not in ("file", "queue.json", "0", "false", "off")


def _sort_key(row: dict) -> tuple:
    seq = row.get("seq")
    try:
        seq_i = int(seq)
    except (TypeError, ValueError):
        seq_i = 10**9
    ident = str(row.get("id") or "").strip().lstrip("#")
    try:
        num = int(ident)
    except ValueError:
        num = 10**9
    return (seq_i, num, str(row.get("repo") or ""))


def _row_from_sql(
    bucket: str,
    repo: str,
    task: str,
    issue_id: str,
    seq: Any,
    url: Any,
    title: Any,
    row_state: Any,
    payload_json: Any,
) -> dict:
    row: dict[str, Any] = {
        "repo": str(repo or "").strip(),
        "task": str(task or "").strip().upper(),
        "id": str(issue_id or "").strip(),
    }
    if seq is not None and str(seq).strip() != "":
        try:
            row["seq"] = int(seq)
        except (TypeError, ValueError):
            pass
    if url:
        row["url"] = str(url).strip()
    if title:
        row["title"] = str(title).strip()
    if row_state:
        row["state"] = str(row_state).strip()
    if payload_json:
        with contextlib.suppress(json.JSONDecodeError, TypeError, ValueError):
            extra = json.loads(str(payload_json))
            if isinstance(extra, dict):
                for k, v in extra.items():
                    if k not in row and v is not None:
                        row[k] = v
    if bucket == "unaccepted" and "line" not in row and row.get("repo") and row.get("id"):
        row.setdefault(
            "line",
            f"{row['task']} {row['repo']}{row['id']}",
        )
    return row


def _ensure_sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS SchemaVersion (
            Version INTEGER NOT NULL PRIMARY KEY,
            AppliedAtUtc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS Job (
            JobId INTEGER PRIMARY KEY AUTOINCREMENT,
            Bucket TEXT NOT NULL,
            Repo TEXT NOT NULL,
            Task TEXT NOT NULL,
            IssueId TEXT NOT NULL,
            Seq INTEGER,
            Url TEXT,
            Title TEXT,
            RowState TEXT,
            PayloadJson TEXT,
            CreatedAtUtc TEXT NOT NULL,
            UpdatedAtUtc TEXT NOT NULL,
            UNIQUE (Bucket, Repo, Task, IssueId)
        );
        """
    )
    if not conn.execute(
        "SELECT 1 FROM SchemaVersion WHERE Version = 1"
    ).fetchone():
        now = _utc_now()
        conn.execute(
            "INSERT INTO SchemaVersion (Version, AppliedAtUtc) VALUES (1, ?)",
            (now,),
        )


@dataclass
class GitjobsConn:
    raw: Any
    backend: str


@contextmanager
def open_store() -> Iterator[GitjobsConn | None]:
    sp = sqlite_path()
    if sp is not None:
        sp.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(sp))
        try:
            _ensure_sqlite_schema(conn)
            yield GitjobsConn(conn, "sqlite")
            conn.commit()
        finally:
            conn.close()
        return
    cs = mssql_connection_string()
    if cs is None:
        yield None
        return
    try:
        import pyodbc
    except ImportError:
        yield None
        return
    conn = pyodbc.connect(cs, timeout=30)
    try:
        yield GitjobsConn(conn, "mssql")
        conn.commit()
    finally:
        conn.close()


def _fetch_jobs_sqlite(conn: sqlite3.Connection) -> list[tuple]:
    return list(
        conn.execute(
            """
            SELECT Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState, PayloadJson
            FROM Job
            ORDER BY Bucket, Seq, Repo, Task, IssueId
            """
        )
    )


def _fetch_jobs_mssql(conn) -> list[tuple]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState, PayloadJson
        FROM gitjobs.Job
        ORDER BY Bucket, Seq, Repo, Task, IssueId
        """
    )
    return list(cur.fetchall())


def project_queue_document() -> dict:
    """Build queue.json-shaped document from gitjobs SQL (no queue file read)."""
    out: dict[str, Any] = {
        "v": 1,
        "unaccepted": [],
        "accepted": [],
        "done": [],
    }
    with open_store() as store:
        if store is None:
            return out
        if store.backend == "sqlite":
            rows = _fetch_jobs_sqlite(store.raw)
        else:
            rows = _fetch_jobs_mssql(store.raw)
        buckets: dict[str, list[dict]] = {b: [] for b in _BUCKETS}
        for row in rows:
            if len(row) < 9:
                continue
            bucket = str(row[0] or "").strip().lower()
            if bucket not in buckets:
                continue
            buckets[bucket].append(_row_from_sql(*row))
        for bucket in _BUCKETS:
            items = buckets[bucket]
            if bucket == "unaccepted":
                items.sort(key=_sort_key)
            out[bucket] = items
    return out


def projected_queue_json_path(home: Path) -> Path:
    return Path(home) / "queue.projected.json"


def publish_projected_queue(home: Path) -> dict:
    """Persist projected JSON beside the chair home and ingest offer preplan."""
    doc = project_queue_document()
    path = projected_queue_json_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    with contextlib.suppress(Exception):
        import gitclaim

        gitclaim.ingest_queue_json(home, doc)
    return doc


def seed_sqlite_job(
    db_path: Path,
    bucket: str,
    row: dict,
) -> None:
    """Test/CI helper: upsert one row into a sqlite gitjobs DB."""
    repo = str(row.get("repo") or "").strip()
    task = str(row.get("task") or "").strip().upper()
    ident = str(row.get("id") or "").strip()
    if not ident.startswith("#") and ident.isdigit():
        ident = f"#{ident}"
    if not repo or not task or not ident:
        raise ValueError("row needs repo, task, id")
    seq = row.get("seq")
    try:
        seq_i = int(seq) if seq is not None else None
    except (TypeError, ValueError):
        seq_i = None
    extra = {k: row[k] for k in _PAYLOAD_KEYS if row.get(k) is not None}
    payload = json.dumps(extra, separators=(",", ":"), sort_keys=True) if extra else None
    now = _utc_now()
    conn = sqlite3.connect(str(db_path))
    try:
        _ensure_sqlite_schema(conn)
        existing = conn.execute(
            "SELECT JobId FROM Job WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
            (bucket, repo, task, ident),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE Job SET Seq=?, Url=?, Title=?, RowState=?, PayloadJson=?, UpdatedAtUtc=?
                WHERE JobId=?
                """,
                (
                    seq_i,
                    row.get("url"),
                    row.get("title"),
                    row.get("state"),
                    payload,
                    now,
                    existing[0],
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO Job (
                    Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState,
                    PayloadJson, CreatedAtUtc, UpdatedAtUtc
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    bucket,
                    repo,
                    task,
                    ident,
                    seq_i,
                    row.get("url"),
                    row.get("title"),
                    row.get("state"),
                    payload,
                    now,
                    now,
                ),
            )
        conn.commit()
    finally:
        conn.close()