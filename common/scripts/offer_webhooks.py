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
