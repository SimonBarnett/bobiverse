#!/usr/bin/env python3
"""Gitjobs SQL writers (FR #10994): mirror queue.json into MSSQL or CI sqlite.

Webhook and hourly resync paths call ``after_queue_write`` from ``gitclaim._write_queue``.
The ircJeeves offer path never imports this module (JSON-only chair).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Iterator

import gitjobs_conn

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
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def sqlite_path() -> Path | None:
    raw = os.environ.get("BOB_GITJOBS_SQLITE_PATH", "").strip()
    if not raw:
        return None
    return Path(raw)


mssql_connection_string = gitjobs_conn.mssql_connection_string


def writers_configured() -> bool:
    return sqlite_path() is not None or mssql_connection_string() is not None


def _job_key(bucket: str, repo: str, task: str, issue_id: str) -> tuple[str, str, str, str]:
    return (
        str(bucket or "").strip().lower(),
        str(repo or "").strip(),
        str(task or "").strip().upper(),
        str(issue_id or "").strip(),
    )


def _issue_id(row: dict) -> str:
    ident = str(row.get("id") or "").strip()
    if not ident:
        return ""
    if ident.startswith("#"):
        return ident
    if ident.isdigit():
        return f"#{ident}"
    return ident


def _payload_json(row: dict) -> str | None:
    extra = {k: row[k] for k in _PAYLOAD_KEYS if row.get(k) is not None}
    if not extra:
        return None
    return json.dumps(extra, separators=(",", ":"), sort_keys=True)


def _row_tuple(bucket: str, row: dict) -> tuple | None:
    if not isinstance(row, dict):
        return None
    repo = str(row.get("repo") or "").strip()
    task = str(row.get("task") or "").strip().upper()
    issue_id = _issue_id(row)
    if not repo or not task or not issue_id:
        return None
    seq = row.get("seq")
    try:
        seq_i = int(seq) if seq is not None and str(seq).strip() != "" else None
    except (TypeError, ValueError):
        seq_i = None
    url = str(row.get("url") or "").strip() or None
    title = str(row.get("title") or "").strip() or None
    row_state = str(row.get("state") or "").strip() or None
    depends = _depends_json(row)
    focus = _focus_priority(row)
    flags = _task_flags_json(row)
    return (
        bucket,
        repo,
        task,
        issue_id,
        seq_i,
        url,
        title,
        row_state,
        _payload_json(row),
        depends,
        focus,
        flags,
    )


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
        CREATE TABLE IF NOT EXISTS JobFlag (
            Bucket TEXT NOT NULL,
            Repo TEXT NOT NULL,
            Task TEXT NOT NULL,
            IssueId TEXT NOT NULL,
            Flag TEXT NOT NULL,
            PRIMARY KEY (Bucket, Repo, Task, IssueId, Flag)
        );
        CREATE TABLE IF NOT EXISTS JobDepend (
            Bucket TEXT NOT NULL,
            Repo TEXT NOT NULL,
            Task TEXT NOT NULL,
            IssueId TEXT NOT NULL,
            DependsRepo TEXT NOT NULL,
            DependsNumber INTEGER NOT NULL,
            PRIMARY KEY (Bucket, Repo, Task, IssueId, DependsRepo, DependsNumber)
        );
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(Job)").fetchall()}
    if "DependsJson" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN DependsJson TEXT")
    if "FocusPriority" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN FocusPriority INTEGER")
    if "TaskFlags" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN TaskFlags TEXT")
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
    """Yield a connection with ``backend`` in (``sqlite``, ``mssql``)."""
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


_DEPENDS_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:\*\*)?Depends-on(?:\*\*)?\s*:\s*([^\n]+)"
)


def _focus_priority(row: dict) -> int | None:
    raw = row.get("focus_priority", row.get("priority"))
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _depends_refs(row: dict) -> list[str]:
    """Normalized ``owner/repo#n`` tokens from depends_on and a Depends-on line."""
    home = str(row.get("repo") or "").strip()
    found: list[str] = []
    raw = row.get("depends_on")
    chunks: list[str] = []
    if isinstance(raw, list):
        chunks.extend(str(x) for x in raw)
    elif isinstance(raw, str) and raw.strip():
        chunks.append(raw)
    blob = f"{row.get('title') or ''}\n{row.get('body') or ''}"
    for m in _DEPENDS_RE.finditer(blob):
        chunks.append(m.group(1))
    seen: set[str] = set()
    for chunk in chunks:
        for tok in re.split(r"[,;\s]+", chunk.strip()):
            tok = tok.strip().strip("`*")
            if not tok or tok.lower() in {"none", "(none)"}:
                continue
            if tok.startswith("#") and home:
                tok = f"{home}{tok}"
            elif "#" not in tok and tok.isdigit() and home:
                tok = f"{home}#{tok}"
            if "#" not in tok:
                continue
            repo_part, _, num = tok.rpartition("#")
            if not num.isdigit() or not repo_part:
                continue
            canon = f"{repo_part}#{int(num)}"
            key = canon.lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(canon)
    return found


_FLAG_RE = re.compile(r"^[a-z0-9][a-z0-9_./-]{0,63}$")
_BOOL_FLAGS = ("needs_human", "hold", "docs_mrb_orphan", "mrb_fix_offer")


def _task_flag_list(row: dict) -> list[str]:
    found: list[str] = []
    raw = row.get("task_flags")
    if isinstance(raw, str):
        raw = [p for p in re.split(r"[,;\s]+", raw) if p]
    if isinstance(raw, list):
        found.extend(str(x) for x in raw)
    for key in _BOOL_FLAGS:
        if row.get(key) in (True, 1, "1", "true", "yes"):
            found.append(key)
    labels = row.get("labels") or []
    if isinstance(labels, str):
        labels = [labels]
    for lab in labels:
        name = lab.get("name") if isinstance(lab, dict) else lab
        token = str(name or "").strip().lower()
        if token in {"hold", "on-hold", "priority/critical"}:
            found.append("hold" if token == "on-hold" else token)
    out: list[str] = []
    seen: set[str] = set()
    for tok in found:
        flag = str(tok or "").strip().lower()
        if not _FLAG_RE.match(flag) or flag in seen:
            continue
        seen.add(flag)
        out.append(flag)
    out.sort()
    return out


def _task_flags_json(row: dict) -> str | None:
    flags = _task_flag_list(row)
    if not flags:
        return None
    return json.dumps(flags, separators=(",", ":"))


def _replace_flags_sqlite(conn, bucket, repo, task, issue_id, flags_json) -> None:
    conn.execute(
        "DELETE FROM JobFlag WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
        (bucket, repo, task, issue_id),
    )
    for flag in json.loads(flags_json or "[]"):
        conn.execute(
            """
            INSERT INTO JobFlag (Bucket, Repo, Task, IssueId, Flag)
            VALUES (?,?,?,?,?)
            """,
            (bucket, repo, task, issue_id, flag),
        )


def _replace_flags_mssql(cur, bucket, repo, task, issue_id, flags_json) -> None:
    cur.execute(
        """
        DELETE FROM gitjobs.JobFlag
        WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?
        """,
        (bucket, repo, task, issue_id),
    )
    for flag in json.loads(flags_json or "[]"):
        cur.execute(
            """
            INSERT INTO gitjobs.JobFlag (Bucket, Repo, Task, IssueId, Flag)
            VALUES (?,?,?,?,?)
            """,
            (bucket, repo, task, issue_id, flag),
        )


def _depends_json(row: dict) -> str | None:
    refs = _depends_refs(row)
    if not refs:
        return None
    return json.dumps(refs, separators=(",", ":"))


def _replace_depends_sqlite(conn, bucket, repo, task, issue_id, depends_json) -> None:
    conn.execute(
        "DELETE FROM JobDepend WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
        (bucket, repo, task, issue_id),
    )
    for ref in json.loads(depends_json or "[]"):
        drepo, _, num = str(ref).rpartition("#")
        conn.execute(
            """
            INSERT INTO JobDepend (Bucket, Repo, Task, IssueId, DependsRepo, DependsNumber)
            VALUES (?,?,?,?,?,?)
            """,
            (bucket, repo, task, issue_id, drepo, int(num)),
        )


def _replace_depends_mssql(cur, bucket, repo, task, issue_id, depends_json) -> None:
    cur.execute(
        """
        DELETE FROM gitjobs.JobDepend
        WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?
        """,
        (bucket, repo, task, issue_id),
    )
    for ref in json.loads(depends_json or "[]"):
        drepo, _, num = str(ref).rpartition("#")
        cur.execute(
            """
            INSERT INTO gitjobs.JobDepend
                (Bucket, Repo, Task, IssueId, DependsRepo, DependsNumber)
            VALUES (?,?,?,?,?,?)
            """,
            (bucket, repo, task, issue_id, drepo, int(num)),
        )


def _upsert_sqlite(conn: sqlite3.Connection, row: tuple) -> None:
    (
        bucket,
        repo,
        task,
        issue_id,
        seq,
        url,
        title,
        row_state,
        payload,
        depends_json,
        focus_priority,
        flags_json,
    ) = row
    now = _utc_now()
    existing = conn.execute(
        "SELECT JobId, CreatedAtUtc FROM Job "
        "WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
        (bucket, repo, task, issue_id),
    ).fetchone()
    created = existing[1] if existing else now
    if existing:
        conn.execute(
            """
            UPDATE Job SET Seq=?, Url=?, Title=?, RowState=?, PayloadJson=?,
                DependsJson=?, FocusPriority=?, TaskFlags=?, UpdatedAtUtc=?
            WHERE JobId=?
            """,
            (
                seq,
                url,
                title,
                row_state,
                payload,
                depends_json,
                focus_priority,
                flags_json,
                now,
                existing[0],
            ),
        )
    else:
        conn.execute(
            """
            INSERT INTO Job (
                Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState,
                PayloadJson, DependsJson, FocusPriority, TaskFlags, CreatedAtUtc, UpdatedAtUtc
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                bucket,
                repo,
                task,
                issue_id,
                seq,
                url,
                title,
                row_state,
                payload,
                depends_json,
                focus_priority,
                flags_json,
                created,
                now,
            ),
        )
    _replace_depends_sqlite(conn, bucket, repo, task, issue_id, depends_json)
    _replace_flags_sqlite(conn, bucket, repo, task, issue_id, flags_json)


def _delete_sqlite_orphans(conn: sqlite3.Connection, keep: set[tuple[str, str, str, str]]) -> int:
    rows = conn.execute(
        "SELECT Bucket, Repo, Task, IssueId FROM Job WHERE Bucket <> 'meta'"
    ).fetchall()
    dropped = 0
    for bucket, repo, task, issue_id in rows:
        key = _job_key(bucket, repo, task, issue_id)
        if key not in keep:
            conn.execute(
                "DELETE FROM JobFlag WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            conn.execute(
                "DELETE FROM JobDepend WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            conn.execute(
                "DELETE FROM Job WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            dropped += 1
    return dropped


def _upsert_mssql(conn, row: tuple) -> None:
    (
        bucket,
        repo,
        task,
        issue_id,
        seq,
        url,
        title,
        row_state,
        payload,
        depends_json,
        focus_priority,
        flags_json,
    ) = row
    cur = conn.cursor()
    cur.execute(
        """
        MERGE gitjobs.Job AS target
        USING (SELECT ? AS Bucket, ? AS Repo, ? AS Task, ? AS IssueId) AS src
        ON target.Bucket = src.Bucket AND target.Repo = src.Repo
           AND target.Task = src.Task AND target.IssueId = src.IssueId
        WHEN MATCHED THEN
            UPDATE SET Seq=?, Url=?, Title=?, RowState=?, PayloadJson=?,
                DependsJson=?, FocusPriority=?, TaskFlags=?, UpdatedAtUtc=SYSUTCDATETIME()
        WHEN NOT MATCHED THEN
            INSERT (Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState,
                PayloadJson, DependsJson, FocusPriority, TaskFlags, CreatedAtUtc, UpdatedAtUtc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                SYSUTCDATETIME(), SYSUTCDATETIME());
        """,
        (
            bucket,
            repo,
            task,
            issue_id,
            seq,
            url,
            title,
            row_state,
            payload,
            depends_json,
            focus_priority,
            flags_json,
            bucket,
            repo,
            task,
            issue_id,
            seq,
            url,
            title,
            row_state,
            payload,
            depends_json,
            focus_priority,
            flags_json,
        ),
    )
    _replace_depends_mssql(cur, bucket, repo, task, issue_id, depends_json)
    _replace_flags_mssql(cur, bucket, repo, task, issue_id, flags_json)


def _delete_mssql_orphans(conn, keep: set[tuple[str, str, str, str]]) -> int:
    cur = conn.cursor()
    cur.execute("SELECT Bucket, Repo, Task, IssueId FROM gitjobs.Job WHERE Bucket <> N'meta'")
    rows = cur.fetchall()
    dropped = 0
    for bucket, repo, task, issue_id in rows:
        key = _job_key(bucket, repo, task, issue_id)
        if key not in keep:
            cur.execute(
                """
                DELETE FROM gitjobs.JobFlag
                WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?
                """,
                (bucket, repo, task, issue_id),
            )
            cur.execute(
                """
                DELETE FROM gitjobs.JobDepend
                WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?
                """,
                (bucket, repo, task, issue_id),
            )
            cur.execute(
                """
                DELETE FROM gitjobs.Job
                WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?
                """,
                (bucket, repo, task, issue_id),
            )
            dropped += 1
    return dropped


def sync_queue_document(doc: dict) -> dict[str, Any]:
    """Upsert all queue buckets to gitjobs SQL and drop rows removed from the doc."""
    if not writers_configured():
        return {"ok": False, "skipped": "not_configured", "upserted": 0, "deleted": 0}
    keep: set[tuple[str, str, str, str]] = set()
    tuples: list[tuple] = []
    for bucket in _BUCKETS:
        for row in doc.get(bucket) or []:
            if not isinstance(row, dict):
                continue
            t = _row_tuple(bucket, row)
            if t is None:
                continue
            tuples.append(t)
            keep.add(_job_key(bucket, t[1], t[2], t[3]))
    upserted = 0
    deleted = 0
    with open_store() as store:
        if store is None:
            return {"ok": False, "skipped": "no_connection", "upserted": 0, "deleted": 0}
        raw = store.raw
        backend = store.backend
        for row in tuples:
            if backend == "mssql":
                _upsert_mssql(raw, row)
            else:
                _upsert_sqlite(raw, row)
            upserted += 1
        if backend == "mssql":
            deleted = _delete_mssql_orphans(raw, keep)
        else:
            deleted = _delete_sqlite_orphans(raw, keep)
    return {"ok": True, "upserted": upserted, "deleted": deleted, "backend": backend}


def after_queue_write(_path: Path, doc: dict) -> None:
    """Called after queue.json is persisted (webhook + resync writers).

    When BOB_GIT_HTTP is set (the chair), /git is the source of truth and this
    process does not open SQL. The callback process leaves that unset and writes
    SQL directly, which is what the webhook updates.
    """
    import gitjobs_client

    if gitjobs_client.http_base():
        if gitjobs_client.push_queue(doc if isinstance(doc, dict) else {}):
            return
    if not writers_configured():
        return
    # Never block queue persistence on SQL drift; writers are drift insurance.
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            sync_queue_document(doc if isinstance(doc, dict) else {})
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            time.sleep(0.05 * (attempt + 1))
    if last_exc is not None:
        raise last_exc