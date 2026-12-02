"""FR #12390: Jeeves offer webhooks — mark-offered is the writer of offered_to.

This module intentionally does not call offer_focus_top, offer_preplan, or other
in-process planners. Future FR-C/D/G handlers extend handle_http on /bob/v1/offer/*.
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


def mark_offered(home: Path, body: bytes | str) -> tuple[int, bytes]:
    """POST mark-offered: stamp offered_to on one unaccepted row (no planner)."""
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


def handle_http(
    verb: str, route: str, body: bytes | str, home: Path
) -> tuple[int, bytes | None]:
    """Dispatch /bob/v1/offer/* — JSON only, no prose bodies."""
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
    """Test hook: this module must not reference in-process offer planners."""
    import inspect

    src = inspect.getsource(mark_offered)
    low = src.lower()
    return not any(name in low for name in _PLANNER_NAMES)
