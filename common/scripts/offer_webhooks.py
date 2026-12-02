"""Offer webhooks. FR #12389: pool-remaining digest lines are not posted."""
from __future__ import annotations

import json
from pathlib import Path


def pool_digest_announce_lines(_doc: dict | None = None) -> list[str]:
    """Pool-remaining digest lines are not posted. OpenCode and Copilot stay elsewhere."""
    return []

def mark_offered(store, repo, task, item_id, seat):
    key = (str(repo), str(task), str(item_id))
    if key in store:
        return {"ok": False, "error": "already_given", "offered_to": store[key]}
    store[key] = str(seat)
    return {"ok": True, "repo": str(repo), "task": str(task), "id": str(item_id), "offered_to": str(seat)}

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


def chair_answer_bored(home, rows, seat) -> dict:
    """!bored goes through already-offered, next-job, and mark. The chair does not write offered_to itself."""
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
    """The chair offered from the webhook instead of the old planner."""
    global _webhook_assigns
    _webhook_assigns += 1


def webhook_assign_count() -> int:
    return _webhook_assigns
