#!/usr/bin/env python3
"""Chair-side client for /git. Commands and hourly resync treat this HTTP resource as source of truth.

The callback process writes SQL in-process. The chair process sets BOB_GIT_HTTP
(default http://127.0.0.1:7700) and does not open SQL itself.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

_BUCKETS = ("unaccepted", "accepted", "done")


def http_base() -> str:
    raw = os.environ.get("BOB_GIT_HTTP", "").strip().rstrip("/")
    if raw in {"", "0", "off", "false"}:
        return ""
    return raw


def _request(verb: str, path: str, body: dict | None = None, timeout: float = 2.0) -> tuple[int, dict]:
    base = http_base()
    if not base:
        return 0, {}
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        base + path,
        data=data,
        method=verb,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            code = int(resp.status)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        code = int(exc.code)
    if not raw:
        return code, {}
    try:
        doc = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        return code, {}
    return code, doc if isinstance(doc, dict) else {}


def put_job(row: dict) -> bool:
    code, _doc = _request("PUT", "/git", row)
    return code == 200


def delete_job(row: dict) -> bool:
    code, _doc = _request("DELETE", "/git", row)
    return code in (200, 404)


def list_jobs(**filt: str) -> list[dict] | None:
    """None when /git is not configured or unreachable."""
    if not http_base():
        return None
    qs = "&".join(f"{k}={urllib.parse.quote(v)}" for k, v in filt.items() if v)
    path = "/git" + (f"?{qs}" if qs else "")
    try:
        code, doc = _request("GET", path, None)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if code != 200:
        return None
    jobs = doc.get("jobs")
    return jobs if isinstance(jobs, list) else []


def _job_body(bucket: str, row: dict) -> dict:
    out = {
        "bucket": bucket,
        "repo": row.get("repo"),
        "task": row.get("task"),
        "issue_id": row.get("id") or row.get("issue_id"),
        "seq": row.get("seq"),
        "url": row.get("url"),
        "title": row.get("title"),
        "row_state": row.get("state") or row.get("row_state"),
        "payload": {k: row.get(k) for k in ("line", "body", "labels", "event", "action", "require_machine", "refs") if row.get(k) is not None} or None,
        "depends_on": row.get("depends_on"),
        "focus_priority": row.get("focus_priority", row.get("priority")),
        "task_flags": row.get("task_flags"),
        "needs_human": row.get("needs_human"),
        "labels": row.get("labels"),
    }
    return out


def push_queue(doc: dict) -> bool:
    """PUT every queue row and DELETE offerable rows /git no longer lists. Meta rows stay."""
    if not http_base() or not isinstance(doc, dict):
        return False
    seen: set[tuple] = set()
    try:
        for bucket in _BUCKETS:
            for row in doc.get(bucket) or []:
                if not isinstance(row, dict):
                    continue
                body = _job_body(bucket, row)
                if not body.get("repo") or not body.get("task") or not body.get("issue_id"):
                    continue
                if not put_job(body):
                    return False
                seen.add((bucket, str(body["repo"]), str(body["task"]).upper(), str(body["issue_id"])))
        for bucket in _BUCKETS:
            current = list_jobs(bucket=bucket)
            if current is None:
                return False
            for job in current:
                key = (bucket, str(job.get("repo")), str(job.get("task") or "").upper(), str(job.get("issue_id")))
                if key not in seen:
                    delete_job({"bucket": bucket, "repo": job.get("repo"), "task": job.get("task"), "issue_id": job.get("issue_id")})
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
    return True


def publish_focus(doc: dict) -> bool:
    """Replace meta FOCUS rows from a focus.json-shaped document."""
    if not http_base() or not isinstance(doc, dict):
        return False
    want: list[dict] = []
    for repo, meta in (doc.get("repos") or {}).items():
        if not isinstance(meta, dict):
            continue
        want.append({
            "bucket": "meta",
            "repo": repo,
            "task": "FOCUS",
            "issue_id": "repo",
            "focus_priority": meta.get("priority"),
            "title": meta.get("label"),
            "payload": {"ts": meta.get("ts") or ""},
        })
    for key, meta in (doc.get("items") or {}).items():
        if not isinstance(meta, dict):
            continue
        want.append({
            "bucket": "meta",
            "repo": meta.get("repo"),
            "task": "FOCUS",
            "issue_id": meta.get("id"),
            "focus_priority": meta.get("rank"),
            "title": meta.get("label"),
            "payload": {"key": key, "ts": meta.get("ts") or ""},
        })
    want.append({
        "bucket": "meta",
        "repo": ".",
        "task": "FOCUS",
        "issue_id": "strict",
        "row_state": "1" if doc.get("strict") else "0",
        "title": "strict",
    })
    try:
        for body in want:
            if not put_job(body):
                return False
        current = list_jobs(bucket="meta", task="FOCUS")
        if current is None:
            return False
        keep = {(str(b["repo"]), str(b["issue_id"])) for b in want}
        for job in current:
            ident = (str(job.get("repo")), str(job.get("issue_id")))
            if ident not in keep:
                delete_job({"bucket": "meta", "repo": job.get("repo"), "task": "FOCUS", "issue_id": job.get("issue_id")})
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
    return True


def focus_from_jobs(jobs: list[dict]) -> dict[str, Any]:
    doc: dict[str, Any] = {"v": 1, "repos": {}, "items": {}, "item_seq": 0, "strict": False}
    for job in jobs:
        if str(job.get("task") or "").upper() != "FOCUS":
            continue
        issue = str(job.get("issue_id") or "")
        repo = str(job.get("repo") or "")
        if issue == "strict" and repo == ".":
            doc["strict"] = str(job.get("row_state") or "") in {"1", "true", "yes"}
            continue
        if issue == "repo":
            doc["repos"][repo] = {
                "priority": int(job.get("focus_priority") or 1),
                "label": job.get("title") or "",
                "ts": "",
            }
            continue
        key = f"{repo}{issue if issue.startswith('#') else '#' + issue}"
        doc["items"][key] = {
            "rank": int(job.get("focus_priority") or 1),
            "repo": repo,
            "id": issue if issue.startswith("#") else f"#{issue}",
            "label": job.get("title") or "",
            "ts": "",
        }
    return doc
