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

import focus_ignore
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
    # One job, one seat. SQL reload is the offer source. Dropping these
    # made the next !bored offer the same row to another seat (#11624).
    "offered_to",
    "offered_ts",
    "offered_channel",
    "offered_via",
    "nick",
    "accepted_by",
    "accepted_ts",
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


def normalize_gitjobs_issue_id(ident: str | int | None) -> str:
    """Canonical ``#N`` IssueId for gitjobs rows (FR #10994 writers, HTTP /git)."""
    s = str(ident or "").strip()
    if not s:
        return ""
    if s.startswith("#"):
        return s
    if s.isdigit():
        return f"#{s}"
    return s


def normalize_gitjobs_task(task: str | None) -> str:
    return str(task or "").strip().upper()


def _job_key(bucket: str, repo: str, task: str, issue_id: str) -> tuple[str, str, str, str]:
    return (
        str(bucket or "").strip().lower(),
        str(repo or "").strip(),
        normalize_gitjobs_task(task),
        normalize_gitjobs_issue_id(issue_id),
    )


def _issue_id(row: dict) -> str:
    return normalize_gitjobs_issue_id(row.get("id"))


def _payload_json(row: dict) -> str | None:
    extra = {k: row[k] for k in _PAYLOAD_KEYS if row.get(k) is not None}
    if not extra:
        return None
    return json.dumps(extra, separators=(",", ":"), sort_keys=True)


def _row_tuple(bucket: str, row: dict) -> tuple | None:
    if not isinstance(row, dict):
        return None
    repo = str(row.get("repo") or "").strip()
    task = normalize_gitjobs_task(str(row.get("task") or ""))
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
        CREATE TABLE IF NOT EXISTS Repo (
            RepoId INTEGER PRIMARY KEY AUTOINCREMENT,
            Name TEXT NOT NULL UNIQUE,
            FocusPriority INTEGER,
            FocusLabel TEXT,
            InFocus INTEGER NOT NULL DEFAULT 0,
            FocusStrict INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS Customer (
            CustomerId INTEGER PRIMARY KEY AUTOINCREMENT,
            Name TEXT NOT NULL UNIQUE,
            Path TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS CustomerTask (
            CustomerId INTEGER NOT NULL,
            Kind TEXT NOT NULL,
            Title TEXT NOT NULL,
            Path TEXT NOT NULL,
            PRIMARY KEY (CustomerId, Kind, Path)
        );
        CREATE TABLE IF NOT EXISTS AgentModel (
            Agent TEXT NOT NULL PRIMARY KEY,
            Cli TEXT NOT NULL,
            ModelName TEXT NOT NULL,
            ContextText TEXT NOT NULL DEFAULT '',
            Effort TEXT NOT NULL DEFAULT '',
            SortOrder INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS CliModel (
            Cli TEXT NOT NULL,
            ModelName TEXT NOT NULL,
            ContextsJson TEXT NOT NULL DEFAULT '[]',
            EffortsJson TEXT NOT NULL DEFAULT '[]',
            RefreshedAt TEXT,
            SortOrder INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (Cli, ModelName)
        );
        CREATE TABLE IF NOT EXISTS JiraTicket (
            TicketKey TEXT NOT NULL PRIMARY KEY,
            Summary TEXT NOT NULL DEFAULT '',
            StatusName TEXT NOT NULL DEFAULT '',
            Assignee TEXT NOT NULL DEFAULT '',
            ProjectKey TEXT NOT NULL DEFAULT '',
            WebhookEvent TEXT NOT NULL DEFAULT '',
            CustomerId INTEGER,
            PayloadJson TEXT NOT NULL,
            UpdatedAtUtc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS Build (
            BuildId INTEGER PRIMARY KEY AUTOINCREMENT,
            RepoId INTEGER NOT NULL,
            Name TEXT NOT NULL UNIQUE,
            Yml TEXT NOT NULL,
            OutputName TEXT NOT NULL,
            InstallTarget TEXT NOT NULL,
            DepJson TEXT NOT NULL DEFAULT '[]',
            VersionText TEXT NOT NULL DEFAULT '',
            RefText TEXT NOT NULL DEFAULT '',
            SortOrder INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS Ci (
            CiId INTEGER PRIMARY KEY AUTOINCREMENT,
            RepoId INTEGER NOT NULL,
            Source TEXT NOT NULL,
            ExternalId TEXT NOT NULL,
            Name TEXT NOT NULL DEFAULT '',
            Status TEXT NOT NULL DEFAULT '',
            Conclusion TEXT NOT NULL DEFAULT '',
            HeadSha TEXT NOT NULL DEFAULT '',
            HtmlUrl TEXT NOT NULL DEFAULT '',
            WorkflowPath TEXT NOT NULL DEFAULT '',
            BuildId INTEGER,
            FailLog TEXT,
            UpdatedAtUtc TEXT NOT NULL,
            UNIQUE (RepoId, Source, ExternalId)
        );
        CREATE TABLE IF NOT EXISTS Hours (
            HoursId TEXT NOT NULL PRIMARY KEY,
            IdempotencyKey TEXT NOT NULL UNIQUE,
            CustomerId INTEGER,
            TaskCustomerId INTEGER,
            TaskKind TEXT,
            TaskPath TEXT,
            Username TEXT,
            Agent TEXT NOT NULL,
            Status TEXT NOT NULL,
            StartUtc TEXT NOT NULL,
            EndUtc TEXT,
            DurationMinutes INTEGER,
            PayloadJson TEXT NOT NULL,
            UpdatedAtUtc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS CustomerRepo (
            CustomerId INTEGER NOT NULL,
            RepoId INTEGER NOT NULL,
            PRIMARY KEY (CustomerId, RepoId)
        );
        CREATE TABLE IF NOT EXISTS Note (
            NoteId INTEGER PRIMARY KEY AUTOINCREMENT,
            RepoId INTEGER NOT NULL,
            JobId INTEGER,
            Author TEXT NOT NULL,
            Body TEXT NOT NULL,
            CreatedAtUtc TEXT NOT NULL DEFAULT (datetime('now'))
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
        CREATE TABLE IF NOT EXISTS Intake (
            IntakeId TEXT NOT NULL PRIMARY KEY,
            Kind TEXT NOT NULL,
            RepoId INTEGER NOT NULL,
            Title TEXT NOT NULL DEFAULT '',
            Body TEXT NOT NULL DEFAULT '',
            TitleKey TEXT NOT NULL DEFAULT '',
            IssueNumber INTEGER,
            Url TEXT,
            State TEXT NOT NULL DEFAULT '',
            CreatedAtUtc TEXT NOT NULL,
            PayloadJson TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS IX_Intake_RepoTitle ON Intake (RepoId, TitleKey);
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(Job)").fetchall()}
    if "DependsJson" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN DependsJson TEXT")
    if "FocusPriority" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN FocusPriority INTEGER")
    if "RepoId" not in cols:
        conn.execute("ALTER TABLE Job ADD COLUMN RepoId INTEGER")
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
                DependsJson=?, FocusPriority=?, UpdatedAtUtc=?
            WHERE JobId=?
            """,
            (seq, url, title, row_state, payload, depends_json, focus_priority, now, existing[0]),
        )
    else:
        conn.execute(
            """
            INSERT INTO Job (
                Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState,
                PayloadJson, DependsJson, FocusPriority, CreatedAtUtc, UpdatedAtUtc
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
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
                created,
                now,
            ),
        )
    _replace_depends_sqlite(conn, bucket, repo, task, issue_id, depends_json)


_CLOSED_PULL_TASKS = ("MRB", "FIX", "UAT")
_OPEN_BUCKETS = ("unaccepted", "accepted")


def _drop_unaccepted_covered_by_done(
    conn, backend: str, keep: set[tuple[str, str, str, str]]
) -> int:
    done = {
        (repo, task, issue_id)
        for bucket, repo, task, issue_id in keep
        if bucket == "done"
    }
    if not done:
        return 0
    dropped = 0
    table = "gitjobs.Job" if backend == "mssql" else "Job"
    depend = "gitjobs.JobDepend" if backend == "mssql" else "JobDepend"
    for repo, task, issue_id in done:
        for bucket in _OPEN_BUCKETS:
            cur = conn.execute(
                f"SELECT 1 FROM {table} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            if cur.fetchone() is None:
                continue
            conn.execute(
                f"DELETE FROM {depend} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            conn.execute(
                f"DELETE FROM {table} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (bucket, repo, task, issue_id),
            )
            dropped += 1
    return dropped


def drop_closed_pull_jobs(repo: str, ident: str) -> int:
    """FR #14567: closed GitHub pull must leave gitjobs unaccepted/accepted.

    The half-size prune skip in ``sync_queue_document`` can keep a closed PR
    RowState=open in SQL, which ``project_queue_document`` then re-offers.
    """
    if not writers_configured():
        return 0
    repo_n = str(repo or "").strip()
    issue_id = normalize_gitjobs_issue_id(ident)
    if not repo_n or not issue_id:
        return 0
    dropped = 0
    with open_store() as store:
        if store is None:
            return 0
        backend = store.backend
        table = "gitjobs.Job" if backend == "mssql" else "Job"
        depend = "gitjobs.JobDepend" if backend == "mssql" else "JobDepend"
        raw = store.raw
        for bucket in _OPEN_BUCKETS:
            for task in _CLOSED_PULL_TASKS:
                cur = raw.execute(
                    f"SELECT 1 FROM {table} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                    (bucket, repo_n, task, issue_id),
                )
                if cur.fetchone() is None:
                    continue
                raw.execute(
                    f"DELETE FROM {depend} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                    (bucket, repo_n, task, issue_id),
                )
                raw.execute(
                    f"DELETE FROM {table} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                    (bucket, repo_n, task, issue_id),
                )
                dropped += 1
    return dropped


def _delete_sqlite_orphans(conn: sqlite3.Connection, keep: set[tuple[str, str, str, str]]) -> int:
    rows = conn.execute(
        "SELECT Bucket, Repo, Task, IssueId FROM Job"
    ).fetchall()
    dropped = 0
    for bucket, repo, task, issue_id in rows:
        key = _job_key(bucket, repo, task, issue_id)
        if key not in keep:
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
                DependsJson=?, FocusPriority=?, UpdatedAtUtc=SYSUTCDATETIME()
        WHEN NOT MATCHED THEN
            INSERT (Bucket, Repo, Task, IssueId, Seq, Url, Title, RowState,
                PayloadJson, DependsJson, FocusPriority, CreatedAtUtc, UpdatedAtUtc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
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
        ),
    )
    _replace_depends_mssql(cur, bucket, repo, task, issue_id, depends_json)


def _gitjobs_digest_home() -> Path:
    raw = os.environ.get("BOB_DIGEST_HOME", "").strip()
    if raw:
        return Path(raw)
    return Path.home() / ".bobiverse"


def _focus_candidate_homes() -> list[Path]:
    """Places a chair focus.json may live.

    BobWebhooks is started with a digest home and a chair home. The service
    account profile often has neither file. A missing file must not be read as
    an explicit empty focus: that wipe is what cleared bobiverse priority 1.
    The fleet file is under the Administrator .bobiverse home.
    """
    homes: list[Path] = []
    for key in ("BOB_DIGEST_HOME", "JEEVES_HOME", "JEEVES_CHAIR_HOME"):
        raw = os.environ.get(key, "").strip()
        if raw:
            homes.append(Path(raw))
    homes.append(Path.home() / ".bobiverse")
    homes.append(Path.home() / ".jeeves")
    drive = os.environ.get("SystemDrive", "C:")
    admin = Path(drive) / "Users" / "Administrator"
    homes.append(admin / ".bobiverse")
    homes.append(admin / ".jeeves")
    return homes


def _focus_json_path(home: Path) -> Path | None:
    """focus.json in this directory. Do not follow BOB_DIGEST_HOME redirection.

    ``focus_ignore._root`` sends every home to ``BOB_DIGEST_HOME`` when that
    variable is set. A service whose digest home has no file would then miss
    the Administrator profile copy and look like an empty focus.
    """
    path = Path(home) / focus_ignore.FOCUS_FILE
    if path.is_file():
        return path
    return None


def focus_source_home() -> Path | None:
    """First home whose focus.json exists. None when every candidate is missing."""
    seen: set[str] = set()
    for home in _focus_candidate_homes():
        path = _focus_json_path(home)
        if path is None:
            continue
        key = str(path).lower()
        if key in seen:
            continue
        seen.add(key)
        return path.parent
    return None


def _load_focus_at(home: Path) -> dict:
    """Read focus.json in ``home`` even when BOB_DIGEST_HOME points elsewhere."""
    key = "BOB_DIGEST_HOME"
    saved = os.environ.get(key)
    os.environ[key] = str(home)
    try:
        return focus_ignore.load_focus(home)
    finally:
        if saved is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = saved


def focus_entries_from_digest() -> tuple[list[tuple[str, dict[str, Any]]], bool]:
    """Chair ``focus.json`` repos for gitjobs.Repo upsert (FR #11324).

    Returns ``([], False)`` both when the file is missing and when it exists
    but lists no repos. Callers that clear InFocus must use ``focus_source_home``
    so a missing file is not treated as an explicit empty focus.
    """
    home = focus_source_home()
    if home is None:
        return [], False
    doc = _load_focus_at(home)
    repos = doc.get("repos") if isinstance(doc.get("repos"), dict) else {}
    strict = bool(doc.get("strict"))
    entries: list[tuple[str, dict[str, Any]]] = []
    for key, meta in repos.items():
        name = focus_ignore.normalize_repo(str(key)) or str(key).strip()
        if not name:
            continue
        if not isinstance(meta, dict):
            meta = {}
        entries.append((name, meta))
    return entries, strict


def _mssql_without_job_focus(row: tuple) -> tuple:
    """Repo table owns focus; do not mirror per-job FocusPriority on MSSQL."""
    if len(row) < 11:
        return row
    return row[:10] + (None,)


def _delete_mssql_orphans(conn, keep: set[tuple[str, str, str, str]]) -> int:
    cur = conn.cursor()
    cur.execute("SELECT Bucket, Repo, Task, IssueId FROM gitjobs.Job")
    rows = cur.fetchall()
    dropped = 0
    for bucket, repo, task, issue_id in rows:
        key = _job_key(bucket, repo, task, issue_id)
        if key not in keep:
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



def _closed_job_keys(raw, backend: str) -> set[tuple[str, str, str]]:
    """Jobs already closed or merged. A later resync must not offer them again."""
    table = "gitjobs.Job" if backend == "mssql" else "Job"
    try:
        cur = raw.execute(
            f"SELECT Repo, Task, IssueId FROM {table} "
            "WHERE LOWER(RowState) IN ('closed', 'merged')"
        )
        return {(str(r[0]), str(r[1]), str(r[2])) for r in cur.fetchall()}
    except Exception:
        return set()


def _delete_closed_offer_twins(raw, backend: str, closed_keys: set[tuple[str, str, str]]) -> int:
    """Remove unaccepted/accepted copies of a job SQL already marked closed."""
    if not closed_keys:
        return 0
    table = "gitjobs.Job" if backend == "mssql" else "Job"
    n = 0
    for repo, task, issue in closed_keys:
        cur = raw.execute(
            f"DELETE FROM {table} WHERE Bucket IN ('unaccepted', 'accepted') "
            "AND Repo=? AND Task=? AND IssueId=?",
            (repo, task, issue),
        )
        n += int(getattr(cur, "rowcount", 0) or 0)
    return n


def sync_queue_document(doc: dict, *, prune_missing: bool | None = None) -> dict[str, Any]:
    """Upsert all queue buckets to gitjobs SQL.

    Drop rows removed from the doc only when ``prune_missing`` is true.
    Queue-file writers pass false so a short stale save cannot empty
    /gitlocal/work. A full GitHub resync passes true.
    """
    if not writers_configured():
        return {"ok": False, "skipped": "not_configured", "upserted": 0, "deleted": 0}
    if prune_missing is None:
        prune_missing = True
        if isinstance(doc, dict) and "_prune_missing" in doc:
            prune_missing = bool(doc.get("_prune_missing"))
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
        closed_keys = _closed_job_keys(raw, backend)
        for row in tuples:
            bucket, repo_k, task_k, issue_k = row[0], row[1], row[2], row[3]
            if bucket in ("unaccepted", "accepted") and (repo_k, task_k, issue_k) in closed_keys:
                continue
            if backend == "mssql":
                _upsert_mssql(raw, _mssql_without_job_focus(row))
            else:
                _upsert_sqlite(raw, row)
            upserted += 1
        deleted += _delete_closed_offer_twins(raw, backend, closed_keys)
        if prune_missing:
            incoming_open = sum(1 for key in keep if key[0] == "unaccepted")
            try:
                if backend == "mssql":
                    cur = raw.execute(
                        "SELECT COUNT(*) FROM gitjobs.Job WHERE Bucket='unaccepted'"
                    )
                else:
                    cur = raw.execute(
                        "SELECT COUNT(*) FROM Job WHERE Bucket='unaccepted'"
                    )
                existing_open = int(cur.fetchone()[0] or 0)
            except Exception:
                existing_open = 0
            # A short stale queue.json must not wipe a full hand-out list.
            # One closed webhook (existing small) and a normal resync still prune.
            if existing_open >= 30 and incoming_open * 2 < existing_open:
                prune_missing = False
        if prune_missing:
            if backend == "mssql":
                deleted = _delete_mssql_orphans(raw, keep)
            else:
                deleted = _delete_sqlite_orphans(raw, keep)
        # FR #14567: even when bulk prune is skipped, unaccepted must not
        # survive the same job already written into done[] (closed PR).
        deleted += _drop_unaccepted_covered_by_done(raw, backend, keep)
        if backend == "mssql":
            _link_job_repos_mssql(raw)
            _sync_focus_repos_mssql(raw)
    return {"ok": True, "upserted": upserted, "deleted": deleted, "backend": backend}


PRIORITY_CUSTOMER_FLAG = "priority-customer"
LOW_FOCUS_PRIORITY = 9


def apply_priority_customer_repos(conn, names: set[str]) -> int:
    """Flag priority-customer repos and add low focus when none is stronger.

    ``names`` are owner/name. An empty set does not clear existing flags.
    Returns how many repos were flagged.
    """
    wanted = {str(n).strip() for n in names if str(n).strip()}
    if not wanted:
        return 0
    cur = conn.cursor()
    for name in sorted(wanted):
        cur.execute("SELECT RepoId FROM gitjobs.Repo WHERE Name=?", name)
        row = cur.fetchone()
        if row is None:
            cur.execute("INSERT INTO gitjobs.Repo (Name) VALUES (?)", name)
            cur.execute("SELECT RepoId FROM gitjobs.Repo WHERE Name=?", name)
            row = cur.fetchone()
        repo_id = int(row[0])
        cur.execute(
            """
            IF NOT EXISTS (
                SELECT 1 FROM gitjobs.RepoFlag WHERE RepoId=? AND Flag=?
            )
            INSERT INTO gitjobs.RepoFlag (RepoId, Flag) VALUES (?, ?)
            """,
            repo_id,
            PRIORITY_CUSTOMER_FLAG,
            repo_id,
            PRIORITY_CUSTOMER_FLAG,
        )
        cur.execute(
            """
            UPDATE gitjobs.Repo
            SET InFocus=1, FocusPriority=?, FocusLabel=N'low', UpdatedAtUtc=SYSUTCDATETIME()
            WHERE RepoId=? AND (FocusPriority IS NULL OR FocusPriority > ?)
            """,
            LOW_FOCUS_PRIORITY,
            repo_id,
            LOW_FOCUS_PRIORITY,
        )
    return len(wanted)


def _link_job_repos_mssql(conn) -> None:
    """Ensure gitjobs.Repo has every Job.Repo and set Job.RepoId."""
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO gitjobs.Repo (Name)
        SELECT DISTINCT j.Repo
        FROM gitjobs.Job AS j
        WHERE j.Repo IS NOT NULL AND LTRIM(RTRIM(j.Repo)) <> ''
          AND NOT EXISTS (
              SELECT 1 FROM gitjobs.Repo AS r WHERE r.Name = j.Repo
          )
        """
    )
    cur.execute(
        """
        UPDATE j
        SET j.RepoId = r.RepoId
        FROM gitjobs.Job AS j
        INNER JOIN gitjobs.Repo AS r ON r.Name = j.Repo
        WHERE j.RepoId IS NULL OR j.RepoId <> r.RepoId
        """
    )


def _repos_table_exists_mssql(cur) -> bool:
    cur.execute(
        """
        SELECT 1 FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = 'gitjobs' AND TABLE_NAME = 'Repo'
        """
    )
    return cur.fetchone() is not None


def _sync_focus_repos_mssql(conn) -> None:
    """Upsert ``focus.json`` onto ``gitjobs.Repo``; clear stale InFocus rows (FR #11324)."""
    cur = conn.cursor()
    if not _repos_table_exists_mssql(cur):
        return
    # A missing focus.json means the chair file was not visible. An existing
    # file with repos:{} still clears every InFocus row (MRB #11331).
    if focus_source_home() is None:
        return
    entries, strict = focus_entries_from_digest()
    focused_names: list[str] = []
    for name, meta in entries:
        focused_names.append(name)
        try:
            priority = int(meta.get("priority"))
        except (TypeError, ValueError):
            priority = None
        label = str(meta.get("label") or "").strip() or None
        if label is not None:
            label = label[:32]
        strict_bit = 1 if strict else 0
        cur.execute(
            """
            MERGE gitjobs.Repo AS target
            USING (SELECT ? AS Name) AS src
            ON target.Name = src.Name
            WHEN MATCHED THEN
                UPDATE SET InFocus = 1, FocusPriority = ?, FocusLabel = ?,
                    FocusStrict = ?, UpdatedAtUtc = SYSUTCDATETIME()
            WHEN NOT MATCHED THEN
                INSERT (Name, InFocus, FocusPriority, FocusLabel, FocusStrict,
                    UpdatedAtUtc)
                VALUES (?, 1, ?, ?, ?, SYSUTCDATETIME());
            """,
            (
                name,
                priority,
                label,
                strict_bit,
                name,
                priority,
                label,
                strict_bit,
            ),
        )
    if focused_names:
        marks = ",".join("?" * len(focused_names))
        cur.execute(
            f"""
            UPDATE gitjobs.Repo
            SET InFocus = 0, FocusPriority = NULL, FocusLabel = NULL,
                FocusStrict = 0, UpdatedAtUtc = SYSUTCDATETIME()
            WHERE InFocus = 1 AND Name NOT IN ({marks})
            """,
            tuple(focused_names),
        )
    else:
        cur.execute(
            """
            UPDATE gitjobs.Repo
            SET InFocus = 0, FocusPriority = NULL, FocusLabel = NULL,
                FocusStrict = 0, UpdatedAtUtc = SYSUTCDATETIME()
            WHERE InFocus = 1
            """
        )
    cur.execute(
        "UPDATE gitjobs.Job SET FocusPriority = NULL WHERE FocusPriority IS NOT NULL"
    )


def after_queue_write(_path: Path, doc: dict, *, prune_missing: bool = False) -> None:
    """Called after queue.json is persisted (webhook + resync writers)."""
    if not writers_configured():
        return
    payload = dict(doc) if isinstance(doc, dict) else {}
    payload["_prune_missing"] = bool(prune_missing)
    # Never block queue persistence on SQL drift; writers are drift insurance.
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            sync_queue_document(payload)
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            time.sleep(0.05 * (attempt + 1))
    if last_exc is not None:
        raise last_exc