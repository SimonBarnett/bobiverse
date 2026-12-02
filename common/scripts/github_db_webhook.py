#!/usr/bin/env python3
"""GitHub deliveries that create and update gitjobs rows.

BobCallback calls this from POST /bob/v1/git, the URL every repo webhook
already uses. This module does not import the Jeeves queue, IRC announce,
or ticket-closure code.
"""
from __future__ import annotations

import json
from typing import Any

import ci_fail_log
import gitjobs_http
import gitjobs_store as store

PATH = "/bob/v1/git"


def _repo_name(payload: dict) -> str:
    repo = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    return str(repo.get("full_name") or "").strip()


def _subject(payload: dict) -> dict | None:
    pr = payload.get("pull_request")
    if isinstance(pr, dict) and pr.get("number"):
        return pr
    issue = payload.get("issue")
    if isinstance(issue, dict) and issue.get("number"):
        return issue
    return None


def _task(payload: dict, event: str) -> str:
    if event.lower() == "pull_request" or isinstance(payload.get("pull_request"), dict):
        return "MRB"
    issue = payload.get("issue")
    if isinstance(issue, dict) and isinstance(issue.get("pull_request"), dict):
        return "MRB"
    return "FR"


def _tables(backend: str) -> tuple[str, str]:
    return gitjobs_http._job_table_id(backend), gitjobs_http._repo_table(backend)


def _ensure_repo_id(conn, backend: str, name: str) -> int:
    table = gitjobs_http._repo_table(backend)
    cur = conn.execute(f"SELECT RepoId FROM {table} WHERE Name=?", (name,))
    rec = cur.fetchone()
    if rec:
        return int(rec[0])
    conn.execute(f"INSERT INTO {table} (Name) VALUES (?)", (name,))
    cur = conn.execute(f"SELECT RepoId FROM {table} WHERE Name=?", (name,))
    rec = cur.fetchone()
    if rec is None:
        raise RuntimeError("repo insert failed")
    return int(rec[0])


def _rename_repo(conn, backend: str, old: str, new: str) -> None:
    if not old or not new or old == new:
        return
    job, repo = _tables(backend)
    conn.execute(f"UPDATE {job} SET Repo=? WHERE Repo=?", (new, old))
    cur = conn.execute(f"SELECT RepoId FROM {repo} WHERE Name=?", (new,))
    if cur.fetchone():
        conn.execute(f"DELETE FROM {repo} WHERE Name=?", (old,))
        return
    conn.execute(f"UPDATE {repo} SET Name=? WHERE Name=?", (new, old))


def _link_repo(conn, backend: str, name: str, repo_id: int) -> None:
    job = gitjobs_http._job_table_id(backend)
    if backend == "sqlite":
        cols = {row[1] for row in conn.execute("PRAGMA table_info(Job)").fetchall()}
        if "RepoId" not in cols:
            conn.execute("ALTER TABLE Job ADD COLUMN RepoId INTEGER")
    conn.execute(f"UPDATE {job} SET RepoId=? WHERE Repo=?", (repo_id, name))


def _buckets(conn, backend: str, repo: str, task: str, issue_id: str) -> list[str]:
    job = gitjobs_http._job_table_id(backend)
    cur = conn.execute(
        f"SELECT Bucket FROM {job} WHERE Repo=? AND Task=? AND IssueId=?",
        (repo, task, issue_id),
    )
    return [str(row[0]) for row in cur.fetchall()]


def _update_fields(conn, backend: str, repo: str, task: str, issue_id: str, subject: dict) -> int:
    job = gitjobs_http._job_table_id(backend)
    sets = []
    args: list[Any] = []
    title = subject.get("title")
    url = subject.get("html_url")
    state = subject.get("state")
    if title:
        sets.append("Title=?")
        args.append(str(title))
    if url:
        sets.append("Url=?")
        args.append(str(url))
    if state:
        sets.append("RowState=?")
        args.append(str(state))
    if not sets:
        return 0
    if backend == "mssql":
        sets.append("UpdatedAtUtc=SYSUTCDATETIME()")
    else:
        sets.append("UpdatedAtUtc=?")
        args.append(store._utc_now())
    args.extend([repo, task, issue_id])
    cur = conn.execute(
        f"UPDATE {job} SET {', '.join(sets)} WHERE Repo=? AND Task=? AND IssueId=?",
        args,
    )
    return int(cur.rowcount or 0)


def _insert(conn, backend: str, bucket: str, repo: str, task: str, issue_id: str, subject: dict) -> None:
    row = gitjobs_http._job_row(
        {"bucket": bucket, "repo": repo, "task": task, "issue_id": issue_id},
        {
            "title": subject.get("title"),
            "url": subject.get("html_url"),
            "row_state": subject.get("state"),
        },
    )
    if backend == "mssql":
        store._upsert_mssql(conn, row)
    else:
        store._upsert_sqlite(conn, row)


def _apply_subject(conn, backend: str, payload: dict, event: str, repo: str) -> dict:
    subject = _subject(payload)
    if subject is None:
        return {"ok": True, "repo": repo, "job": False}
    task = _task(payload, event)
    issue_id = store.normalize_gitjobs_issue_id(subject.get("number"))
    action = str(payload.get("action") or "").lower()
    state = str(subject.get("state") or "").lower()
    job = gitjobs_http._job_table_id(backend)
    if action == "deleted":
        conn.execute(
            f"DELETE FROM {job} WHERE Repo=? AND Task=? AND IssueId=?",
            (repo, task, issue_id),
        )
        return {"ok": True, "repo": repo, "task": task, "issue_id": issue_id, "deleted": True}
    if action == "closed" or state == "closed":
        conn.execute(
            f"DELETE FROM {job} WHERE Repo=? AND Task=? AND IssueId=? AND Bucket<>?",
            (repo, task, issue_id, "done"),
        )
        if "done" not in _buckets(conn, backend, repo, task, issue_id):
            _insert(conn, backend, "done", repo, task, issue_id, subject)
        else:
            _update_fields(conn, backend, repo, task, issue_id, subject)
        return {"ok": True, "repo": repo, "task": task, "issue_id": issue_id, "bucket": "done"}
    if not _buckets(conn, backend, repo, task, issue_id):
        _insert(conn, backend, "unaccepted", repo, task, issue_id, subject)
        bucket = "unaccepted"
    else:
        _update_fields(conn, backend, repo, task, issue_id, subject)
        bucket = _buckets(conn, backend, repo, task, issue_id)[0]
    return {"ok": True, "repo": repo, "task": task, "issue_id": issue_id, "bucket": bucket}


def _ci_subject(payload: dict, event: str) -> dict | None:
    key = "workflow_run" if event == "workflow_run" else "check_run"
    subject = payload.get(key)
    if not isinstance(subject, dict) or subject.get("id") is None:
        return None
    return subject


def _ci_table(backend: str) -> str:
    return "gitjobs.Ci" if backend == "mssql" else "Ci"


def _match_build_id(conn, backend: str, repo_id: int, name: str, path: str) -> int | None:
    build_t = "gitjobs.Build" if backend == "mssql" else "Build"
    repo_t = "gitjobs.Repo" if backend == "mssql" else "Repo"
    try:
        cur = conn.execute(f"SELECT Name FROM {repo_t} WHERE RepoId=?", (repo_id,))
        repo_row = cur.fetchone()
        cur = conn.execute(f"SELECT BuildId, Name, Yml FROM {build_t}")
        rows = cur.fetchall()
    except Exception:
        return None
    repo_name = str(repo_row[0] if repo_row else "").lower()
    path_l = path.replace("\\", "/").lower()
    name_l = name.lower()
    base = path_l.rsplit("/", 1)[-1].removesuffix(".yml")
    exact: list[int] = []
    same_repo: list[tuple[int, str]] = []
    for build_id, build_name, yml in rows:
        yml_l = str(yml or "").replace("\\", "/").lower()
        bname = str(build_name or "").lower()
        if path_l and (yml_l == path_l or yml_l.endswith("/" + path_l) or path_l.endswith("/" + yml_l)):
            exact.append(int(build_id))
        elif name_l and bname == name_l:
            exact.append(int(build_id))
        elif base and bname == base:
            exact.append(int(build_id))
        elif repo_name and yml_l.startswith(repo_name + ":"):
            same_repo.append((int(build_id), bname))
    if exact:
        return exact[0]
    if not same_repo:
        return None
    for build_id, bname in same_repo:
        if name_l and name_l in bname:
            return build_id
    return same_repo[0][0]


def _apply_ci(conn, backend: str, payload: dict, event: str, repo_id: int) -> dict:
    subject = _ci_subject(payload, event)
    if subject is None:
        return {"ok": False, "error": "missing ci subject"}
    table = _ci_table(backend)
    external_id = str(subject.get("id"))
    name = str(subject.get("name") or "")[:200]
    path = str(subject.get("path") or "")[:400]
    build_id = _match_build_id(conn, backend, repo_id, name, path)
    conclusion = str(subject.get("conclusion") or "")[:32]
    fail_log = ci_fail_log.fail_log_from_subject(subject, conclusion) or None
    fields = (
        name,
        str(subject.get("status") or "")[:32],
        conclusion,
        str(subject.get("head_sha") or "")[:64],
        str(subject.get("html_url") or "")[:400],
        path,
        build_id,
        fail_log,
    )
    cur = conn.execute(
        f"SELECT CiId FROM {table} WHERE RepoId=? AND Source=? AND ExternalId=?",
        (repo_id, event, external_id),
    )
    existing = cur.fetchone()
    if existing:
        if backend == "mssql":
            conn.execute(
                f"UPDATE {table} SET Name=?, Status=?, Conclusion=?, HeadSha=?, HtmlUrl=?, "
                "WorkflowPath=?, BuildId=?, FailLog=?, UpdatedAtUtc=SYSUTCDATETIME() WHERE CiId=?",
                (*fields, int(existing[0])),
            )
        else:
            conn.execute(
                f"UPDATE {table} SET Name=?, Status=?, Conclusion=?, HeadSha=?, HtmlUrl=?, "
                "WorkflowPath=?, BuildId=?, FailLog=?, UpdatedAtUtc=? WHERE CiId=?",
                (*fields, store._utc_now(), int(existing[0])),
            )
        return {
            "ok": True,
            "ci": "updated",
            "source": event,
            "external_id": external_id,
            "build_id": build_id,
        }
    if backend == "mssql":
        conn.execute(
            f"INSERT INTO {table} (RepoId, Source, ExternalId, Name, Status, Conclusion, "
            "HeadSha, HtmlUrl, WorkflowPath, BuildId, FailLog) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (repo_id, event, external_id, *fields),
        )
    else:
        conn.execute(
            f"INSERT INTO {table} "
            "(RepoId, Source, ExternalId, Name, Status, Conclusion, HeadSha, HtmlUrl, "
            "WorkflowPath, BuildId, FailLog, UpdatedAtUtc) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (repo_id, event, external_id, *fields, store._utc_now()),
        )
    return {
        "ok": True,
        "ci": "inserted",
        "source": event,
        "external_id": external_id,
        "build_id": build_id,
    }


def apply_github_event(payload: dict, event: str = "") -> dict | None:
    """Create or update Repo and Job. None when the database is not open."""
    if not isinstance(payload, dict):
        return {"ok": False, "error": "malformed"}
    ev = (event or "").strip().lower()
    with store.open_store() as gj:
        if gj is None:
            return None
        conn = gj.raw
        backend = gj.backend
        if ev == "repository":
            changes = payload.get("changes") if isinstance(payload.get("changes"), dict) else {}
            repo_changes = changes.get("repository") if isinstance(changes.get("repository"), dict) else {}
            name_change = repo_changes.get("name") if isinstance(repo_changes.get("name"), dict) else {}
            old_short = str(name_change.get("from") or "").strip()
            full = _repo_name(payload)
            owner = full.split("/", 1)[0] if "/" in full else ""
            if old_short and owner:
                _rename_repo(conn, backend, f"{owner}/{old_short}", full)
            if str(payload.get("action") or "").lower() == "deleted":
                return {"ok": True, "repo": full, "deleted_repo": True}
            if not full:
                return {"ok": False, "error": "missing repository"}
            repo_id = _ensure_repo_id(conn, backend, full)
            return {"ok": True, "repo": full, "repo_id": repo_id}
        full = _repo_name(payload)
        if not full:
            return {"ok": False, "error": "missing repository"}
        repo_id = _ensure_repo_id(conn, backend, full)
        if ev in ("workflow_run", "check_run"):
            result = _apply_ci(conn, backend, payload, ev, repo_id)
            result["repo"] = full
            result["repo_id"] = repo_id
            return result
        if ev not in ("issues", "pull_request"):
            return {"ok": True, "repo": full, "repo_id": repo_id, "ignored": ev or "empty"}
        result = _apply_subject(conn, backend, payload, ev, full)
        _link_repo(conn, backend, full, repo_id)
        result["repo_id"] = repo_id
        return result


def result_body(result: dict | None) -> tuple[int, bytes]:
    if result is None:
        return 503, b'{"ok":false,"error":"gitjobs_unconfigured"}'
    if not result.get("ok"):
        err = str(result.get("error") or "malformed")
        return 400, json.dumps({"ok": False, "error": err}).encode("utf-8")
    return 200, json.dumps(result, separators=(",", ":")).encode("utf-8")
