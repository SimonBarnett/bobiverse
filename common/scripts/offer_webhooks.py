"""Offer webhooks.

Pool-remaining digest lines are not posted. mark-offered writes offered_to on
the queue. The in-memory helpers record a give for the simple FR pins.
This module does not call the in-process offer planners.
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

import gitclaim

MARK_OFFERED_PATH = "/bob/v1/offer/mark-offered"
ALREADY_OFFERED_PATH = "/bob/v1/offer/already-offered"
NEXT_JOB_PATH = "/bob/v1/offer/next-job"
CLEAR_OFFERED_PATH = "/bob/v1/offer/clear-offered"

_PLANNER_NAMES = frozenset(
    {
        "offer_focus_top",
        "offer_top",
        "offer_after_done",
        "offer_to_idle_seats",
        "rebuild_offer_preplan",
        "offer_preplan_order",
    }
)


def pool_digest_announce_lines(_doc: dict | None = None) -> list[str]:
    """Pool-remaining digest lines are not posted."""
    return []


def _json(code: int, obj: dict[str, Any]) -> tuple[int, bytes]:
    return code, json.dumps(obj, separators=(",", ":")).encode("utf-8")


def _parse_object(body: bytes | str) -> dict[str, Any] | tuple[int, bytes]:
    raw = body if isinstance(body, bytes) else (body or "").encode("utf-8")
    if not raw.strip():
        return _json(400, {"ok": False, "error": "empty_body"})
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _json(400, {"ok": False, "error": "malformed_json"})
    if not isinstance(doc, dict):
        return _json(400, {"ok": False, "error": "payload_must_be_object"})
    return doc


def _job_out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "repo": row.get("repo"),
        "task": row.get("task"),
        "id": row.get("id"),
        "url": row.get("url"),
        "title": row.get("title"),
        "offered_to": row.get("offered_to"),
        "offered_ts": row.get("offered_ts"),
        "offered_channel": row.get("offered_channel"),
        "offered_via": row.get("offered_via"),
    }


def _mark_store(store, repo, task, item_id, seat):
    key = (str(repo), str(task), str(item_id))
    if key in store:
        return {"ok": False, "error": "already_given", "offered_to": store[key]}
    store[key] = str(seat)
    return {"ok": True, "repo": str(repo), "task": str(task), "id": str(item_id), "offered_to": str(seat)}


def _mark_http(home: Path, body: bytes | str) -> tuple[int, bytes]:
    parsed = _parse_object(body)
    if not isinstance(parsed, dict):
        return parsed

    repo = str(parsed.get("repo") or "").strip()
    task = str(parsed.get("task") or "").strip().upper()
    ident = gitclaim._norm_row_id(
        parsed.get("id") or parsed.get("issue_id") or parsed.get("number")
    )
    seat = str(parsed.get("seat") or parsed.get("nick") or "").strip()
    channel = str(parsed.get("channel") or parsed.get("shop") or "").strip()

    if not repo or not task or not ident or not seat:
        return _json(400, {"ok": False, "error": "missing_fields"})

    want = gitclaim._job_key(repo, task, ident)
    try:
        with gitclaim._lock(home):
            doc = gitclaim._load_queue_unlocked(home)
            unaccepted = doc.get("unaccepted")
            if not isinstance(unaccepted, list):
                unaccepted = []
                doc["unaccepted"] = unaccepted
            idx: int | None = None
            for i, row in enumerate(unaccepted):
                if not isinstance(row, dict):
                    continue
                if gitclaim._job_key(row.get("repo"), row.get("task"), row.get("id")) == want:
                    idx = i
                    break
            if idx is None:
                return _json(404, {"ok": False, "error": "row_not_found"})

            job = dict(unaccepted[idx])
            prev_to = str(job.get("offered_to") or "").strip()
            job["offered_to"] = seat
            gitclaim.stamp_cli_exit_retry_used(job)
            job["offered_ts"] = gitclaim._utc_now()
            if channel:
                job["offered_channel"] = channel
            job["offered_via"] = "mark-offered"
            resolved = gitclaim.resolve_assign_url(job)
            if resolved:
                job["url"] = resolved
            unaccepted[idx] = job
            gitclaim._write_queue(gitclaim.queue_path(home), doc)
            if prev_to and gitclaim._seat_key(prev_to) != gitclaim._seat_key(seat):
                with contextlib.suppress(Exception):
                    gitclaim._clear_job_seat_holds_unlocked(
                        home, repo, task, ident, except_nick=seat
                    )
            with contextlib.suppress(Exception):
                gitclaim._note_seat_hold_unlocked(home, seat, job)
    except (TimeoutError, OSError):
        return _json(503, {"ok": False, "error": "queue_busy"})

    return _json(200, {"ok": True, "job": _job_out(job)})


def mark_offered(home_or_store, body_or_repo=None, task=None, item_id=None, seat=None):
    """Queue writer for HTTP, or in-memory give for the simple pins."""
    if isinstance(home_or_store, dict):
        return _mark_store(home_or_store, body_or_repo, task, item_id, seat)
    return _mark_http(Path(home_or_store), body_or_repo if body_or_repo is not None else b"")


def already_offered(store, seat):
    rows = [
        {"repo": repo, "task": task, "id": item_id, "offered_to": who}
        for (repo, task, item_id), who in store.items()
        if who == seat
    ]
    return {"offered": bool(rows), "rows": rows}


def next_job(store, rows):
    for row in rows:
        key = (str(row.get("repo", "")), str(row.get("task", "")), str(row.get("id", "")))
        if key not in store:
            return {"job": {"repo": key[0], "task": key[1], "id": key[2]}}
    return {"job": None}


def answer_bored(store, rows, seat):
    if already_offered(store, seat)["offered"]:
        return {"assign": None, "reason": "already_offered"}
    found = next_job(store, rows)["job"]
    if not found:
        return {"assign": None}
    marked = mark_offered(store, found["repo"], found["task"], found["id"], seat)
    if not marked.get("ok"):
        return {"assign": None, "reason": marked.get("error")}
    return {"assign": marked}


def on_ready(store, rows, seat):
    return {"assign": None}


def bored_seconds(store, rows, seat):
    import time
    start = time.monotonic()
    answer_bored(store, rows, seat)
    return time.monotonic() - start


def clear_offered(store, repo, task, item_id):
    store.pop((str(repo), str(task), str(item_id)), None)
    return {"ok": True, "offered_to": ""}


def ear_bored_moments():
    return ["start", "after_work"]


def format_build_line(payload):
    wr = payload.get("workflow_run") if isinstance(payload.get("workflow_run"), dict) else {}
    name = str(wr.get("name") or "").strip()
    if not name:
        return ""
    action = str(payload.get("action") or "").strip().lower()
    status = str(wr.get("status") or "").strip().lower()
    conclusion = str(wr.get("conclusion") or "").strip().lower()
    if action in ("requested", "in_progress") or status in ("queued", "in_progress", "waiting"):
        if conclusion:
            return ""
        return "Build %s START" % name
    if action == "completed" or status == "completed":
        if conclusion == "success":
            return "Build %s PASS" % name
        if conclusion in ("failure", "cancelled", "canceled", "timed_out", "startup_failure"):
            return "Build %s FAIL" % name
    return ""


def _store_path(home) -> Path:
    return Path(home) / "offer-webhooks.json"


def load_store(home) -> dict:
    path = _store_path(home)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    store = {}
    if isinstance(raw, list):
        for row in raw:
            if not isinstance(row, dict):
                continue
            key = (str(row.get("repo") or ""), str(row.get("task") or ""), str(row.get("id") or ""))
            who = str(row.get("offered_to") or "")
            if who:
                store[key] = who
    return store


def save_store(home, store) -> None:
    rows = [
        {"repo": repo, "task": task, "id": item_id, "offered_to": who}
        for (repo, task, item_id), who in store.items()
    ]
    path = _store_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")


def chair_already_offered(home, seat) -> dict:
    return already_offered(load_store(home), seat)


def chair_mark_offered(home, row, seat) -> dict:
    store = load_store(home)
    picked = next_job(store, [row or {}])
    if not (picked or {}).get("job"):
        return {"ok": False, "error": "already_given"}
    job = picked["job"]
    body = mark_offered(store, job.get("repo"), job.get("task"), job.get("id"), seat)
    save_store(home, store)
    return body


def chair_answer_bored(home, rows, seat) -> dict:
    store = load_store(home)
    body = answer_bored(store, rows or [], seat)
    save_store(home, store)
    return body


def chair_clear_done(home, repo, task, item_id) -> dict:
    store = load_store(home)
    body = clear_offered(store, repo, task, item_id)
    save_store(home, store)
    return body


def chair_clear_seat(home, seat) -> None:
    store = load_store(home)
    for row in list(already_offered(store, str(seat))["rows"]):
        clear_offered(store, row["repo"], row["task"], row["id"])
    save_store(home, store)


def ear_may_say_bored(moment: str) -> bool:
    return str(moment) in ear_bored_moments()


_last_bored_s = 0.0
_webhook_assigns = 0


def note_bored_elapsed(seconds: float) -> None:
    global _last_bored_s
    _last_bored_s = float(seconds)


def last_bored_elapsed() -> float:
    return _last_bored_s


def chair_used_webhook() -> None:
    global _webhook_assigns
    _webhook_assigns += 1


def webhook_assign_count() -> int:
    return _webhook_assigns


def handle_http(
    verb: str, route: str, body: bytes | str, home: Path
) -> tuple[int, bytes | None]:
    method = (verb or "").upper()
    path = (route or "").split("?", 1)[0]
    if path == MARK_OFFERED_PATH:
        if method != "POST":
            return 405, None
        return mark_offered(home, body)
    if path in (ALREADY_OFFERED_PATH, NEXT_JOB_PATH, CLEAR_OFFERED_PATH):
        return 501, _json(501, {"ok": False, "error": "not_implemented"})[1]
    return 404, None


def source_has_no_planner_calls() -> bool:
    import inspect

    src = inspect.getsource(mark_offered)
    low = src.lower()
    return not any(name in low for name in _PLANNER_NAMES)
