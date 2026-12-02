"""Offer webhooks. FR #12389: pool-remaining digest lines are not posted."""
from __future__ import annotations


def pool_digest_announce_lines(_doc: dict | None = None) -> list[str]:
    """Pool-remaining digest lines are not posted. OpenCode and Copilot stay elsewhere."""
    return []

_chair_store: dict = {}


def chair_mark_offered(row: dict, seat: str) -> dict:
    """Chair assign path. Same mark the tests call."""
    picked = next_job(_chair_store, [row or {}])
    if not (picked or {}).get("job"):
        return {"ok": False, "error": "already_given"}
    return mark_offered(
        _chair_store,
        (row or {}).get("repo"),
        (row or {}).get("task"),
        (row or {}).get("id"),
        seat,
    )


def mark_offered(store, repo, task, item_id, seat):
    key = (str(repo), str(task), str(item_id))
    if key in store:
        return {"ok": False, "error": "already_given", "offered_to": store[key]}
    store[key] = str(seat)
    return {"ok": True, "repo": str(repo), "task": str(task), "id": str(item_id), "offered_to": str(seat)}

def chair_already_offered(seat: str) -> dict:
    return already_offered(_chair_store, seat)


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

def chair_answer_bored(rows, seat: str) -> dict:
    return answer_bored(_chair_store, rows or [], seat)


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

def chair_clear_done(repo, task, item_id) -> dict:
    return clear_offered(_chair_store, repo, task, item_id)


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
