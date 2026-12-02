"""Offer webhooks. FR #12389: pool-remaining digest lines are not posted."""
from __future__ import annotations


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
