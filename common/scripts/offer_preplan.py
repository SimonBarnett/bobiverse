"""In-memory offerable plan from JSON (FR #10996 / #10997).

Jeeves builds and refreshes an ordered plan from projected queue JSON without
opening SqlClient or live GitHub on the offer path. Priority-bearing JSON
updates (``priority/critical``, tip-prefer FIX/MRB, focus order) re-sort the
plan in-process; hourly resync is not required for order to move.
"""
from __future__ import annotations

import contextlib
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_plans: dict[str, dict[str, Any]] = {}


def _home_key(home: Path) -> str:
    return str(Path(home).resolve())


def row_key(row: dict) -> str:
    rid = str(row.get("id") or "").strip().lstrip("#")
    return f"{row.get('repo')}|{str(row.get('task') or '').strip().upper()}|{rid}"


def _rows_from_doc(doc: dict | list[dict] | None) -> list[dict]:
    if doc is None:
        return []
    if isinstance(doc, list):
        return [r for r in doc if isinstance(r, dict)]
    if isinstance(doc, dict):
        return [r for r in (doc.get("unaccepted") or []) if isinstance(r, dict)]
    return []


def priority_row_signature(home: Path, row: dict) -> str:
    """Stable signature of JSON-local fields that affect ``offer_sort_key``."""
    import focus_ignore as fi

    labels = row.get("labels") or []
    if isinstance(labels, str):
        labels = [labels]
    norm_labels = sorted(
        {
            (str(x.get("name") if isinstance(x, dict) else x) or "").strip().lower()
            for x in labels
            if (str(x.get("name") if isinstance(x, dict) else x) or "").strip()
        }
    )
    parts = [
        "1" if fi.row_is_priority_critical(row) else "0",
        str(fi._tip_prefer_rank(row)),
        str(fi._release_blocker_rank(row)),
        str(row.get("repo") or ""),
        str(row.get("task") or "").upper(),
        ",".join(norm_labels),
        str(row.get("ts") or row.get("created_at") or ""),
        str(row.get("title") or "")[:120],
    ]
    # Item/repo focus ranks come from focus.json at sort time.
    try:
        fdoc = fi.load_focus(home)
        ir = fi.item_rank(fdoc, row)
        parts.append("i" + str(ir) if ir is not None else "i-")
        ent = fi._repo_entry(fdoc, str(row.get("repo") or ""))
        parts.append("r" + str(ent[0]) if ent else "r-")
    except Exception:
        parts.extend(("i?", "r?"))
    return "|".join(parts)


def clear_plan(home: Path) -> None:
    with _lock:
        _plans.pop(_home_key(home), None)


def load_plan(home: Path) -> dict[str, Any] | None:
    with _lock:
        raw = _plans.get(_home_key(home))
        return dict(raw) if isinstance(raw, dict) else None


def ingest_json_queue(
    home: Path,
    doc: dict | list[dict] | None,
    *,
    source: str = "json",
) -> list[dict]:
    """Rebuild in-memory plan order from JSON queue shape (no GitHub)."""
    import focus_ignore as fi

    rows = _rows_from_doc(doc)
    ordered = fi.sort_unaccepted_rows(home, list(rows))
    order_keys = [row_key(r) for r in ordered]
    sigs = {row_key(r): priority_row_signature(home, r) for r in rows}
    fingerprint = "|".join(sorted(row_key(r) for r in rows))
    with _lock:
        prev = _plans.get(_home_key(home)) or {}
        gen = int(prev.get("generation") or 0)
        prev_sigs = prev.get("priority_sigs") if isinstance(prev.get("priority_sigs"), dict) else {}
        if prev_sigs != sigs or str(prev.get("fingerprint") or "") != fingerprint:
            gen += 1
        _plans[_home_key(home)] = {
            "v": 1,
            "generation": gen,
            "source": str(source or "json"),
            "fingerprint": fingerprint,
            "order": order_keys,
            "priority_sigs": sigs,
            "resort_reason": "priority_json" if gen > int(prev.get("generation") or 0) else "",
        }
    return ordered


def plan_generation(home: Path) -> int:
    p = load_plan(home) or {}
    return int(p.get("generation") or 0)


def plan_covers_rows(home: Path, rows: list[dict]) -> bool:
    p = load_plan(home)
    if not p:
        return False
    want = "|".join(sorted(row_key(r) for r in rows if isinstance(r, dict)))
    return str(p.get("fingerprint") or "") == want


def ordered_rows(home: Path, rows: list[dict]) -> list[dict] | None:
    """Rows in memory-plan order when the plan fingerprint matches ``rows``."""
    p = load_plan(home)
    if not p or not plan_covers_rows(home, rows):
        return None
    by_key = {row_key(r): r for r in rows if isinstance(r, dict)}
    out: list[dict] = []
    for k in p.get("order") or []:
        r = by_key.get(str(k))
        if r is not None:
            out.append(r)
    # Append any row missing from the plan (should not happen when fingerprints match).
    seen = {row_key(r) for r in out}
    for r in rows:
        if isinstance(r, dict) and row_key(r) not in seen:
            out.append(r)
    return out


def ingest_json_report(home: Path, report: dict | None) -> list[dict]:
    """Ingest ``queue`` or top-level ``unaccepted`` from a /bob/v1/report JSON body."""
    if not isinstance(report, dict):
        return ingest_json_queue(home, [], source="report")
    q = report.get("queue")
    if isinstance(q, dict) and q.get("unaccepted") is not None:
        doc = {
            "unaccepted": list(q.get("unaccepted") or []),
        }
        return ingest_json_queue(home, doc, source="report-queue")
    if report.get("unaccepted") is not None:
        return ingest_json_queue(home, report, source="report")
    return ingest_json_queue(home, [], source="report-empty")