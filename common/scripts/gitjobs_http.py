#!/usr/bin/env python3
"""HTTP resource /git for gitjobs rows (WALRUS\\BOB database git).

Jeeves and other localhost callers use GET, PUT, PATCH, POST, and DELETE.
POST is an upsert, the same as PUT. Identity is bucket + repo + task + issue_id.
The offer path does not import this module.
"""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import gitjobs_store as store

GIT_PATH = "/git"
_BUCKETS = frozenset({"unaccepted", "accepted", "done", "meta"})
_MUTABLE = ("seq", "url", "title", "row_state", "payload", "depends_on", "focus_priority")


def _json(code: int, obj: dict) -> tuple[int, bytes]:
    return code, json.dumps(obj, separators=(",", ":")).encode("utf-8")


def _table(backend: str) -> str:
    return "gitjobs.Job" if backend == "mssql" else "Job"


def _qs(path: str) -> dict[str, str]:
    raw = parse_qs(urlsplit(path).query, keep_blank_values=False)
    return {k: v[-1] for k, v in raw.items() if v and v[-1] != ""}


def _body_obj(body: bytes | str) -> dict | tuple[int, bytes]:
    if isinstance(body, str):
        raw = body.encode("utf-8")
    else:
        raw = body or b""
    if not raw.strip():
        return {}
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _json(400, {"error": "malformed_json"})
    if not isinstance(doc, dict):
        return _json(400, {"error": "payload_must_be_object"})
    return doc


def _identity(src: dict) -> dict | tuple[int, bytes]:
    bucket = str(src.get("bucket") or "").strip()
    repo = str(src.get("repo") or "").strip()
    task = str(src.get("task") or "").strip()
    issue = src.get("issue_id", src.get("issue", src.get("number")))
    issue_id = "" if issue is None else str(issue).strip()
    if bucket not in _BUCKETS:
        return _json(400, {"error": "bad_bucket"})
    if not repo or not task or not issue_id:
        return _json(400, {"error": "missing_identity"})
    if len(repo) > 256 or len(task) > 16 or len(issue_id) > 32:
        return _json(400, {"error": "identity_too_long"})
    return {"bucket": bucket, "repo": repo, "task": task, "issue_id": issue_id}


def _row_out(rec: tuple) -> dict[str, Any]:
    payload = rec[8]
    parsed: Any = None
    if payload:
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = payload
    return {
        "job_id": rec[0],
        "bucket": rec[1],
        "repo": rec[2],
        "task": rec[3],
        "issue_id": rec[4],
        "seq": rec[5],
        "url": rec[6],
        "title": rec[7],
        "row_state": rec[9],
        "payload": parsed,
        "depends_on": json.loads(rec[10]) if rec[10] else [],
        "focus_priority": rec[11],
        "task_flags": json.loads(rec[12]) if rec[12] else [],
    }


def _select_sql(backend: str) -> str:
    t = _table(backend)
    return (
        f"SELECT JobId, Bucket, Repo, Task, IssueId, Seq, Url, Title, PayloadJson, RowState, "
        f"DependsJson, FocusPriority, TaskFlags FROM {t}"
    )


def _one(conn, backend: str, ident: dict) -> dict | None:
    sql = (
        _select_sql(backend)
        + " WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?"
    )
    cur = conn.execute(
        sql, (ident["bucket"], ident["repo"], ident["task"], ident["issue_id"])
    )
    rec = cur.fetchone()
    return None if rec is None else _row_out(tuple(rec))


def _list(conn, backend: str, filt: dict) -> list[dict]:
    sql = _select_sql(backend)
    where = []
    args: list[Any] = []
    for col, key in (
        ("Bucket", "bucket"),
        ("Repo", "repo"),
        ("Task", "task"),
        ("IssueId", "issue_id"),
    ):
        if filt.get(key):
            where.append(f"{col}=?")
            args.append(filt[key])
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY UpdatedAtUtc DESC"
    cur = conn.execute(sql, args)
    return [_row_out(tuple(r)) for r in cur.fetchall()]


def _payload_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, separators=(",", ":"))


def _job_row(ident: dict, fields: dict) -> tuple:
    src = {
        "repo": ident["repo"],
        "title": fields.get("title"),
        "body": fields.get("body") or "",
        "depends_on": fields.get("depends_on"),
        "focus_priority": fields.get("focus_priority", fields.get("priority")),
        "task_flags": fields.get("task_flags"),
        "needs_human": fields.get("needs_human"),
        "labels": fields.get("labels"),
    }
    return (
        ident["bucket"],
        ident["repo"],
        ident["task"],
        ident["issue_id"],
        fields.get("seq"),
        fields.get("url"),
        fields.get("title"),
        fields.get("row_state", fields.get("state")),
        _payload_text(fields.get("payload")),
        store._depends_json(src),
        store._focus_priority(src),
        store._task_flags_json(src),
    )


def handle_git_http(verb: str, path: str, body: bytes | str) -> tuple[int, bytes]:
    """Serve /git. Returns HTTP status and a JSON body."""
    method = (verb or "").upper()
    if urlsplit(path).path.rstrip("/") != GIT_PATH:
        return _json(404, {"error": "not_found"})
    if method not in ("GET", "HEAD", "PUT", "PATCH", "POST", "DELETE"):
        return _json(405, {"error": "method_not_allowed"})
    with store.open_store() as gj:
        if gj is None:
            return _json(503, {"error": "gitjobs_unconfigured"})
        conn = gj.raw
        backend = gj.backend
        if method in ("GET", "HEAD"):
            rows = _list(conn, backend, _qs(path))
            if method == "HEAD":
                return 200, b""
            return _json(200, {"jobs": rows})
        doc = _body_obj(body)
        if isinstance(doc, tuple):
            return doc
        merged = {**_qs(path), **doc}
        ident = _identity(merged)
        if isinstance(ident, tuple):
            return ident
        if method == "DELETE":
            t = _table(backend)
            dep = "gitjobs.JobDepend" if backend == "mssql" else "JobDepend"
            flag = "gitjobs.JobFlag" if backend == "mssql" else "JobFlag"
            conn.execute(
                f"DELETE FROM {flag} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (ident["bucket"], ident["repo"], ident["task"], ident["issue_id"]),
            )
            conn.execute(
                f"DELETE FROM {dep} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (ident["bucket"], ident["repo"], ident["task"], ident["issue_id"]),
            )
            cur = conn.execute(
                f"DELETE FROM {t} WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?",
                (ident["bucket"], ident["repo"], ident["task"], ident["issue_id"]),
            )
            n = cur.rowcount if cur.rowcount is not None else 0
            if n < 1:
                return _json(404, {"error": "not_found"})
            return _json(200, {"ok": True, "deleted": ident})
        if method == "PATCH":
            current = _one(conn, backend, ident)
            if current is None:
                return _json(404, {"error": "not_found"})
            fields = dict(current)
            if "payload" in doc:
                fields["payload"] = doc.get("payload")
            for key in (
                "seq",
                "url",
                "title",
                "row_state",
                "depends_on",
                "focus_priority",
                "task_flags",
                "needs_human",
                "labels",
            ):
                if key in doc:
                    fields[key] = doc.get(key)
            row = _job_row(ident, fields)
        else:
            row = _job_row(ident, doc)
        if backend == "sqlite":
            store._upsert_sqlite(conn, row)
        else:
            store._upsert_mssql(conn, row)
        saved = _one(conn, backend, ident)
        return _json(200, {"ok": True, "job": saved})
