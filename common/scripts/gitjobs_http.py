#!/usr/bin/env python3
"""HTTP resource /gitlocal for gitjobs rows (WALRUS\\BOB database git).

/bob/v1/git stays the incoming GitHub webhook. This resource is the local
database API: GET, PUT, PATCH, POST, and DELETE. POST is an upsert, the same
as PUT. Identity is bucket + repo + task + issue_id.

GET /gitlocal/work is the sorted hand-out list (focus, task, dependencies).
A row whose open predecessor carries label hold or on-hold is omitted, so
!bored cannot offer it. An unheld open predecessor stays. A closed
predecessor does not gate. A predecessor missing from SQL is read from the
public issue (cached); if that read fails the child is omitted.
/gitlocal/notes is agent comments. PATCH with a GitHub payload is a shallow
update: title, url, and state only.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import gitjobs_store as store

GIT_PATH = "/gitlocal"
WORK_PATH = "/gitlocal/work"
NOTES_PATH = "/gitlocal/notes"
_TASK_RANK = {"MRB": 0, "UAT": 1, "FR": 2, "FIX": 3}
# Same shapes as gitclaim.REAP_SILENT_TITLE_RE and SEAT_WIRE_RECEIPT_TITLE_RE.
_RECEIPT_TITLE_RE = re.compile(
    r"(?i)^reap:\s*silent\b|^seat\s+(?:GIVEUP|NACK)\s+|^seat\s+NAK\s+\S+\s+!bored\b"
)
# Parent digests are not implementable FRs (ACK then GIVEUP no-pull-url).
_DIGEST_TITLE_RE = re.compile(r"(?i)^Digest:\s+\S")
_BUCKETS = frozenset({"unaccepted", "accepted", "done"})
_MUTABLE = ("seq", "url", "title", "row_state", "payload", "depends_on", "focus_priority")
_OFFER_PINS = ("offered_to", "offered_ts", "offered_channel", "offered_via")
_HOLD_LABELS = frozenset({"hold", "on-hold"})
_HELD_TTL_S = 120.0
_held_cache: dict[str, tuple[float, bool]] = {}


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
    bucket = str(src.get("bucket") or "").strip().lower()
    repo = str(src.get("repo") or "").strip()
    task = store.normalize_gitjobs_task(str(src.get("task") or ""))
    issue = src.get("issue_id", src.get("issue", src.get("number")))
    issue_id = store.normalize_gitjobs_issue_id(issue)
    if bucket not in _BUCKETS:
        return _json(400, {"error": "bad_bucket"})
    if not repo or not task or not issue_id:
        return _json(400, {"error": "missing_identity"})
    if len(repo) > 256 or len(task) > 16 or len(issue_id) > 32:
        return _json(400, {"error": "identity_too_long"})
    return {"bucket": bucket, "repo": repo, "task": task, "issue_id": issue_id}


def _promote_offer_pins(row: dict[str, Any]) -> None:
    """Surface queue offer stamps from PayloadJson for /gitlocal/work (FR #11669)."""
    payload = row.get("payload")
    if not isinstance(payload, dict):
        return
    for key in _OFFER_PINS:
        if str(row.get(key) or "").strip():
            continue
        val = payload.get(key)
        if val is not None and str(val).strip():
            row[key] = val


def _row_out(rec: tuple) -> dict[str, Any]:
    payload = rec[8]
    parsed: Any = None
    if payload:
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = payload
    row = {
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
    }
    _promote_offer_pins(row)
    return row


def _select_sql(backend: str) -> str:
    t = _table(backend)
    return (
        f"SELECT JobId, Bucket, Repo, Task, IssueId, Seq, Url, Title, PayloadJson, RowState, "
        f"DependsJson, FocusPriority FROM {t}"
    )


def _one_for_update(conn, backend: str, ident: dict) -> dict | None:
    """Read one job and hold the row until this request commits.

    Two chairs can both see a job with an empty pin. The second pin must
    wait, then lose, instead of overwriting the first seat.
    """
    if backend == "sqlite":
        try:
            conn.execute("BEGIN IMMEDIATE")
        except Exception:
            pass
    lock = " WITH (UPDLOCK, ROWLOCK)" if backend == "mssql" else ""
    sql = (
        _select_sql(backend).replace(f"FROM {_table(backend)}", f"FROM {_table(backend)}{lock}", 1)
        + " WHERE Bucket=? AND Repo=? AND Task=? AND IssueId=?"
    )
    cur = conn.execute(
        sql, (ident["bucket"], ident["repo"], ident["task"], ident["issue_id"])
    )
    rec = cur.fetchone()
    return None if rec is None else _row_out(tuple(rec))


def _pinned_nick(payload) -> str:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("offered_to") or "").strip()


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


def _list_filters(filt: dict) -> dict:
    """Normalize GET query filters to stored row shape (FR #11263; writes via ``_identity``)."""
    out = dict(filt)
    if out.get("task"):
        out["task"] = store.normalize_gitjobs_task(out["task"])
    if out.get("issue_id"):
        out["issue_id"] = store.normalize_gitjobs_issue_id(out["issue_id"])
    return out


def _list(conn, backend: str, filt: dict) -> list[dict]:
    filt = _list_filters(filt)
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
    )


def _path(path: str) -> str:
    return urlsplit(path).path.rstrip("/") or "/"


def _note_table(backend: str) -> str:
    return "gitjobs.Note" if backend == "mssql" else "Note"


def _repo_table(backend: str) -> str:
    return "gitjobs.Repo" if backend == "mssql" else "Repo"


def _job_table_id(backend: str) -> str:
    return "gitjobs.Job" if backend == "mssql" else "Job"


def _focus_ranks(conn, backend: str) -> dict[str, int]:
    try:
        cur = conn.execute(
            f"SELECT Name, FocusPriority, InFocus FROM {_repo_table(backend)}"
        )
        rows = cur.fetchall()
    except Exception:
        return {}
    out: dict[str, int] = {}
    for name, pri, inf in rows:
        if not inf:
            continue
        try:
            out[str(name).lower()] = int(pri if pri is not None else 9)
        except (TypeError, ValueError):
            out[str(name).lower()] = 9
    return out


def _focus_is_strict(conn, backend: str) -> bool:
    """True when any in-focus repo was stored with FocusStrict."""
    try:
        cur = conn.execute(
            f"SELECT FocusStrict FROM {_repo_table(backend)} WHERE InFocus=1"
        )
        rows = cur.fetchall()
    except Exception:
        return False
    for (bit,) in rows:
        if bit:
            return True
    return False


def _open_keys(conn, backend: str) -> set[str]:
    cur = conn.execute(
        f"SELECT Repo, IssueId FROM {_job_table_id(backend)} "
        "WHERE Bucket IN ('unaccepted', 'accepted')"
    )
    keys: set[str] = set()
    for repo, issue in cur.fetchall():
        num = str(issue or "").lstrip("#")
        keys.add(f"{str(repo).lower()}#{num}")
    return keys


def _dep_key(repo: str, token: str) -> str:
    tok = str(token or "").strip().lower()
    if not tok:
        return ""
    if "/" not in tok:
        num = tok.lstrip("#")
        return f"{repo.lower()}#{num}"
    return tok if tok.count("#") == 1 else ""


def _blocked(row: dict, open_keys: set[str]) -> bool:
    for token in row.get("depends_on") or []:
        key = _dep_key(str(row.get("repo") or ""), str(token))
        if key and key in open_keys:
            return True
    return False


def _payload_labels(payload: Any) -> set[str]:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return set()
    if not isinstance(payload, dict):
        return set()
    labels = payload.get("labels") or []
    names: set[str] = set()
    if not isinstance(labels, list):
        return names
    for item in labels:
        name = item.get("name") if isinstance(item, dict) else item
        if name:
            names.add(str(name).strip().lower())
    return names


def _row_key(repo: Any, issue_id: Any) -> str:
    num = str(issue_id or "").lstrip("#")
    return f"{str(repo or '').lower()}#{num}"


def _row_held_open(row: dict) -> bool:
    if str(row.get("bucket") or "").lower() == "done":
        return False
    if str(row.get("row_state") or "").lower() == "closed":
        return False
    return bool(_payload_labels(row.get("payload")) & _HOLD_LABELS)


def _held_open_keys(conn, backend: str) -> tuple[set[str], set[str]]:
    """Open jobs labelled hold/on-hold, and every job key stored in SQL."""
    if conn is None:
        return set(), set()
    cur = conn.execute(
        f"SELECT Repo, IssueId, Bucket, RowState, PayloadJson FROM {_job_table_id(backend)}"
    )
    held: set[str] = set()
    known: set[str] = set()
    for repo, issue, bucket, state, payload in cur.fetchall():
        row = {
            "repo": repo,
            "issue_id": issue,
            "bucket": bucket,
            "row_state": state,
            "payload": payload,
        }
        key = _row_key(repo, issue)
        if key.endswith("#") or key.startswith("#"):
            continue
        known.add(key)
        if _row_held_open(row):
            held.add(key)
    return held, known


def _github_issue_held(key: str) -> bool:
    """True when the public issue is open and labelled hold or on-hold.

    A failed read is held, so a child of an unknown predecessor is not offered.
    """
    now = time.monotonic()
    hit = _held_cache.get(key)
    if hit is not None and now - hit[0] < _HELD_TTL_S:
        return hit[1]
    held = True
    try:
        owner_repo, num = key.rsplit("#", 1)
        if "/" not in owner_repo or not num.isdigit():
            held = True
        else:
            req = Request(
                f"https://api.github.com/repos/{owner_repo}/issues/{num}",
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "jeeves-workfeed",
                },
            )
            with urlopen(req, timeout=4) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            state = str(doc.get("state") or "").lower()
            names = _payload_labels({"labels": doc.get("labels") or []})
            held = state == "open" and bool(names & _HOLD_LABELS)
    except Exception:
        held = True
    _held_cache[key] = (now, held)
    return held


def _merge_offer_pin(payload: Any, doc: dict) -> dict:
    """Keep the rest of the payload and set or clear the seat pin."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {}
    base = dict(payload) if isinstance(payload, dict) else {}
    nick = str(doc.get("offered_to") or "").strip()
    if nick:
        base["offered_to"] = nick
        when = str(doc.get("offered_ts") or "").strip()
        if when:
            base["offered_ts"] = when
        return base
    for key in _OFFER_PINS:
        base.pop(key, None)
    return base


def _predecessor_held(row: dict, held_keys: set[str], known_keys: set[str]) -> bool:
    """True when an open predecessor is held. Closed and unheld predecessors are not."""
    for token in row.get("depends_on") or []:
        key = _dep_key(str(row.get("repo") or ""), str(token))
        if not key:
            continue
        if key in held_keys:
            return True
        if key in known_keys:
            continue
        if _github_issue_held(key):
            return True
    return False


def _issue_num(issue_id: str) -> int:
    digits = "".join(ch for ch in str(issue_id) if ch.isdigit())
    return int(digits) if digits else 0


def _payload_body(payload: Any) -> str:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("body") or "")


def _row_is_digest_parent(row: dict) -> bool:
    """FR #9304 / #13811: digest gate rows must not appear on /gitlocal/work."""
    title = str(row.get("title") or "").strip()
    if _DIGEST_TITLE_RE.match(title):
        return True
    import gitclaim

    labels = _payload_labels(row.get("payload"))
    probe = {
        "task": "FR",
        "title": title,
        "body": _payload_body(row.get("payload")),
        "labels": sorted(labels),
    }
    return bool(
        gitclaim.row_is_digest_gate(probe) or gitclaim.row_skip_fr_digest_parent(probe)
    )


def _work_list(conn, backend: str, filt: dict) -> list[dict]:
    query = {"bucket": filt.get("bucket") or "unaccepted"}
    if filt.get("repo"):
        query["repo"] = filt["repo"]
    if filt.get("task"):
        query["task"] = filt["task"]
    rows = _list(conn, backend, query)
    open_keys = _open_keys(conn, backend)
    held_keys, known_keys = _held_open_keys(conn, backend)
    focus = _focus_ranks(conn, backend)
    show_blocked = str(filt.get("include_blocked") or "") in ("1", "true", "yes")
    ready = []
    for row in rows:
        # FR #14317: stale SQL rows keep row_state=closed after GitHub closed the issue.
        if str(row.get("row_state") or "").strip().lower() == "closed":
            continue
        if _predecessor_held(row, held_keys, known_keys):
            continue
        # A row already handed to a seat is not offerable to anyone else.
        show_offered = str(filt.get("include_offered") or "") in ("1", "true", "yes")
        if str(row.get("offered_to") or "").strip() and not show_offered:
            continue
        blocked = _blocked(row, open_keys)
        if blocked and not show_blocked:
            continue
        title = str(row.get("title") or "").strip()
        if _RECEIPT_TITLE_RE.match(title) or _row_is_digest_parent(row):
            continue
        import gitclaim

        labels_tuple = tuple(sorted(_payload_labels(row.get("payload"))))
        if gitclaim.issue_skip_fr_reason(
            title=title,
            body=_payload_body(row.get("payload")),
            labels=labels_tuple,
            state=str(row.get("row_state") or "open"),
        ):
            continue
        row = dict(row)
        row["blocked"] = blocked
        ready.append(row)
    # Strict focus keeps unfocused repos off the hand-out list. An empty rank
    # map means InFocus was not loaded; do not hide every job in that case.
    if focus and _focus_is_strict(conn, backend):
        ready = [row for row in ready if str(row.get("repo") or "").lower() in focus]
    ready.sort(
        key=lambda row: (
            focus.get(str(row["repo"]).lower(), 100),
            _TASK_RANK.get(str(row["task"]), 9),
            _issue_num(str(row["issue_id"])),
        )
    )
    return ready


def apply_github_shallow(payload: dict, event: str = "") -> dict | None:
    """Update title, url, and state from a GitHub webhook. Other columns stay."""
    with store.open_store() as gj:
        if gj is None:
            return None
        return _shallow_on(gj.raw, gj.backend, payload, event)


def _shallow_on(conn, backend: str, payload: dict, event: str) -> dict | None:
    if not isinstance(payload, dict):
        return None
    repo_obj = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    repo = str(repo_obj.get("full_name") or "").strip()
    subject = payload.get("pull_request") if isinstance(payload.get("pull_request"), dict) else None
    if subject is None and isinstance(payload.get("issue"), dict):
        subject = payload.get("issue")
    if not repo or not isinstance(subject, dict) or not subject.get("number"):
        return None
    task = "MRB" if event.lower() == "pull_request" or payload.get("pull_request") else "FR"
    issue_id = store.normalize_gitjobs_issue_id(subject.get("number"))
    title = subject.get("title")
    url = subject.get("html_url")
    state = subject.get("state")
    table = _job_table_id(backend)
    sets = []
    args: list[Any] = []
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
        return None
    now = store._utc_now()
    sets.append("UpdatedAtUtc=?")
    args.append(now)
    args.extend([repo, task, issue_id])
    cur = conn.execute(
        f"UPDATE {table} SET {', '.join(sets)} WHERE Repo=? AND Task=? AND IssueId=?",
        args,
    )
    changed = cur.rowcount if cur.rowcount is not None else 0
    action = str(payload.get("action") or "")
    if changed < 1 and action not in ("closed", "deleted"):
        ident = {
            "bucket": "unaccepted",
            "repo": repo,
            "task": task,
            "issue_id": issue_id,
        }
        row = _job_row(
            ident,
            {"title": title, "url": url, "row_state": state},
        )
        if backend == "sqlite":
            store._upsert_sqlite(conn, row)
        else:
            store._upsert_mssql(conn, row)
        changed = 1
    return {"ok": True, "updated": changed, "repo": repo, "task": task, "issue_id": issue_id}


def _notes_list(conn, backend: str, filt: dict) -> list[dict]:
    sql = (
        f"SELECT n.NoteId, n.RepoId, r.Name, n.JobId, n.Author, n.Body, n.CreatedAtUtc "
        f"FROM {_note_table(backend)} AS n "
        f"INNER JOIN {_repo_table(backend)} AS r ON r.RepoId = n.RepoId"
    )
    where = []
    args: list[Any] = []
    if filt.get("repo"):
        where.append("r.Name=?")
        args.append(filt["repo"])
    if filt.get("note_id"):
        where.append("n.NoteId=?")
        args.append(int(filt["note_id"]))
    if filt.get("job_id"):
        where.append("n.JobId=?")
        args.append(int(filt["job_id"]))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY n.CreatedAtUtc"
    cur = conn.execute(sql, args)
    out = []
    for rec in cur.fetchall():
        out.append(
            {
                "note_id": rec[0],
                "repo_id": rec[1],
                "repo": rec[2],
                "job_id": rec[3],
                "author": rec[4],
                "body": rec[5],
                "created_at": str(rec[6]),
            }
        )
    return out


def _repo_id(conn, backend: str, name: str) -> int | None:
    cur = conn.execute(
        f"SELECT RepoId FROM {_repo_table(backend)} WHERE Name=?",
        (name,),
    )
    rec = cur.fetchone()
    if rec:
        return int(rec[0])
    conn.execute(f"INSERT INTO {_repo_table(backend)} (Name) VALUES (?)", (name,))
    cur = conn.execute(
        f"SELECT RepoId FROM {_repo_table(backend)} WHERE Name=?",
        (name,),
    )
    rec = cur.fetchone()
    return None if rec is None else int(rec[0])


def _handle_notes(method: str, path: str, body: bytes | str, conn, backend: str):
    filt = _qs(path)
    if method in ("GET", "HEAD"):
        if method == "HEAD":
            return 200, b""
        return _json(200, {"notes": _notes_list(conn, backend, filt)})
    doc = _body_obj(body)
    if isinstance(doc, tuple):
        return doc
    merged = {**filt, **doc}
    if method == "DELETE":
        note_id = merged.get("note_id")
        if not note_id:
            return _json(400, {"error": "missing_note_id"})
        cur = conn.execute(
            f"DELETE FROM {_note_table(backend)} WHERE NoteId=?",
            (int(note_id),),
        )
        if (cur.rowcount or 0) < 1:
            return _json(404, {"error": "not_found"})
        return _json(200, {"ok": True, "deleted": int(note_id)})
    if method == "PATCH":
        note_id = merged.get("note_id")
        if not note_id or "body" not in doc:
            return _json(400, {"error": "missing_note_patch"})
        cur = conn.execute(
            f"UPDATE {_note_table(backend)} SET Body=? WHERE NoteId=?",
            (str(doc.get("body") or ""), int(note_id)),
        )
        if (cur.rowcount or 0) < 1:
            return _json(404, {"error": "not_found"})
        rows = _notes_list(conn, backend, {"note_id": note_id})
        return _json(200, {"ok": True, "note": rows[0] if rows else None})
    repo = str(merged.get("repo") or "").strip()
    author = str(merged.get("author") or "").strip()
    text = merged.get("body")
    if not repo or not author or not str(text or "").strip():
        return _json(400, {"error": "missing_note"})
    repo_id = _repo_id(conn, backend, repo)
    job_id = merged.get("job_id")
    job_val = int(job_id) if job_id not in (None, "") else None
    conn.execute(
        f"INSERT INTO {_note_table(backend)} (RepoId, JobId, Author, Body) VALUES (?, ?, ?, ?)",
        (repo_id, job_val, author[:128], str(text)),
    )
    rows = _notes_list(conn, backend, {"repo": repo})
    return _json(200, {"ok": True, "note": rows[-1] if rows else None})


def handle_git_http(verb: str, path: str, body: bytes | str) -> tuple[int, bytes]:
    """Serve /gitlocal. Returns HTTP status and a JSON body."""
    method = (verb or "").upper()
    route = _path(path)
    # FR #13152: workflow progress is a file store. It must not open SQL or POST the chair.
    if route == "/gitlocal/build":
        import build_gitlocal

        hit = build_gitlocal.handle(method, path, body)
        if hit is not None:
            return hit
    if route not in (GIT_PATH, WORK_PATH, NOTES_PATH):
        return _json(404, {"error": "not_found"})
    if method not in ("GET", "HEAD", "PUT", "PATCH", "POST", "DELETE"):
        return _json(405, {"error": "method_not_allowed"})
    with store.open_store() as gj:
        if gj is None:
            return _json(503, {"error": "gitjobs_unconfigured"})
        conn = gj.raw
        backend = gj.backend
        if route == NOTES_PATH:
            return _handle_notes(method, path, body, conn, backend)
        if route == WORK_PATH:
            if method not in ("GET", "HEAD"):
                return _json(405, {"error": "method_not_allowed"})
            if method == "HEAD":
                return 200, b""
            return _json(200, {"work": _work_list(conn, backend, _qs(path))})
        if method in ("GET", "HEAD"):
            rows = _list(conn, backend, _qs(path))
            if method == "HEAD":
                return 200, b""
            return _json(200, {"jobs": rows})
        doc = _body_obj(body)
        if isinstance(doc, tuple):
            return doc
        if method == "PATCH" and isinstance(doc.get("repository"), dict):
            shallow = _shallow_on(conn, backend, doc, "")
            if shallow is None:
                return _json(400, {"error": "shallow_incomplete"})
            return _json(200, {"ok": True, "shallow": shallow})
        merged = {**_qs(path), **doc}
        ident = _identity(merged)
        if isinstance(ident, tuple):
            return ident
        if method == "DELETE":
            t = _table(backend)
            dep = "gitjobs.JobDepend" if backend == "mssql" else "JobDepend"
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
            claiming = "offered_to" in doc and str(doc.get("offered_to") or "").strip()
            current = _one_for_update(conn, backend, ident) if claiming else _one(conn, backend, ident)
            if current is None:
                return _json(404, {"error": "not_found"})
            fields = dict(current)
            if claiming:
                nick = str(doc.get("offered_to") or "").strip()
                holder = _pinned_nick(fields.get("payload"))
                if holder and holder.lower() != nick.lower():
                    return _json(409, {"error": "already_offered", "offered_to": holder})
            if "payload" in doc:
                fields["payload"] = doc.get("payload")
            if "offered_to" in doc:
                fields["payload"] = _merge_offer_pin(fields.get("payload"), doc)
            for key in ("seq", "url", "title", "row_state", "depends_on", "focus_priority"):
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
