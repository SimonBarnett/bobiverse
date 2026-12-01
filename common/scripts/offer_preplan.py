"""In-memory offerable plan from JSON (FR #10996 / #10997).

Jeeves reads this plan on the offer path (no SQL). JSON ingest / chair start
rebuilds the plan; ``offer_focus_top`` uses it for ordering and zero-GitHub
freshness when the fingerprint matches the current unaccepted set.

FR #10997: priority-bearing JSON (labels, focus, tip ranks) re-sorts the plan
in-process without a GitHub resync when priority signatures change.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_MEM: dict[str, dict[str, Any]] = {}


def _home_key(home: Path) -> str:
    try:
        return str(Path(home).expanduser().resolve())
    except OSError:
        return str(Path(home).expanduser())


def row_key(row: dict) -> str:
    rid = str(row.get("id") or "").strip().lstrip("#")
    return f"{row.get('repo')}|{str(row.get('task') or '').strip().upper()}|{rid}"


def _row_fingerprint(rows: list[dict]) -> str:
    parts = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        parts.append(
            f"{r.get('repo')}|{r.get('task')}|{str(r.get('id') or '').lstrip('#')}"
        )
    return "|".join(sorted(parts))


def _rows_from_doc(doc: dict | list[dict] | None) -> list[dict]:
    if doc is None:
        return []
    if isinstance(doc, list):
        return [r for r in doc if isinstance(r, dict)]
    if isinstance(doc, dict):
        rows = doc.get("unaccepted")
        if isinstance(rows, list):
            return [r for r in rows if isinstance(r, dict)]
        return []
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
    try:
        fdoc = fi.load_focus(home)
        ir = fi.item_rank(fdoc, row)
        parts.append("i" + str(ir) if ir is not None else "i-")
        ent = fi._repo_entry(fdoc, str(row.get("repo") or ""))
        parts.append("r" + str(ent[0]) if ent else "r-")
    except Exception:
        parts.extend(("i?", "r?"))
    return "|".join(parts)


def _ordered_row_keys(home: Path, rows: list[dict]) -> list[tuple[str, str, str]]:
    import focus_ignore as fi

    ordered = fi.sort_unaccepted_rows(home, list(rows))
    out: list[tuple[str, str, str]] = []
    for r in ordered:
        if not isinstance(r, dict):
            continue
        out.append(
            (
                str(r.get("repo") or ""),
                str(r.get("task") or ""),
                str(r.get("id") or ""),
            )
        )
    return out


def _rebuild_plan(
    home: Path,
    rows: list[dict],
    *,
    source: str = "json",
) -> list[dict]:
    """Shared rebuild for #10996 and #10997 ingest paths."""
    import focus_ignore as fi

    src = [r for r in rows if isinstance(r, dict)]
    ordered = fi.sort_unaccepted_rows(home, list(src))
    key = _home_key(home)
    sigs = {row_key(r): priority_row_signature(home, r) for r in src}
    fingerprint = _row_fingerprint(src)
    key_fingerprint = "|".join(sorted(row_key(r) for r in src))
    with _lock:
        prev = _MEM.get(key) or {}
        gen = int(prev.get("generation") or 0)
        prev_sigs = (
            prev.get("priority_sigs") if isinstance(prev.get("priority_sigs"), dict) else {}
        )
        prev_gen = int(prev.get("generation") or 0)
        if (
            prev_sigs != sigs
            or str(prev.get("fingerprint") or "") != fingerprint
            or str(prev.get("key_fingerprint") or "") != key_fingerprint
        ):
            gen = prev_gen + 1
        _MEM[key] = {
            "v": 2,
            "generation": gen,
            "source": str(source or "json"),
            "fingerprint": fingerprint,
            "key_fingerprint": key_fingerprint,
            "order": _ordered_row_keys(home, src),
            "order_keys": [row_key(r) for r in ordered],
            "ordered_rows": ordered,
            "priority_sigs": sigs,
            "resort_reason": "priority_json" if gen > prev_gen else "",
        }
    return ordered


def rebuild_offer_preplan(home: Path, rows: list[dict] | None = None) -> list[dict]:
    """Rebuild in-memory plan from unaccepted rows (no GitHub, no SQL)."""
    import gitclaim

    src = list(rows) if rows is not None else list(gitclaim.load_unaccepted(home))
    return _rebuild_plan(home, src, source="rebuild")


def ingest_queue_json(home: Path, doc: dict | None) -> list[dict]:
    """Ingest a queue-shaped JSON document and rebuild the memory plan (#10996)."""
    if not isinstance(doc, dict):
        return rebuild_offer_preplan(home, [])
    return _rebuild_plan(home, _rows_from_doc(doc), source="queue-json")


def ingest_json_queue(
    home: Path,
    doc: dict | list[dict] | None,
    *,
    source: str = "json",
) -> list[dict]:
    """Rebuild in-memory plan order from JSON queue shape (#10997)."""
    return _rebuild_plan(home, _rows_from_doc(doc), source=source)


def ingest_queue_json_text(home: Path, raw: str) -> list[dict]:
    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, ValueError, TypeError):
        doc = {}
    return ingest_queue_json(home, doc if isinstance(doc, dict) else {})


def load_offer_preplan(home: Path) -> dict[str, Any] | None:
    with _lock:
        raw = _MEM.get(_home_key(home))
        return dict(raw) if isinstance(raw, dict) else None


def load_plan(home: Path) -> dict[str, Any] | None:
    return load_offer_preplan(home)


def offer_preplan_fresh(home: Path, rows: list[dict] | None = None) -> bool:
    doc = load_offer_preplan(home)
    if not doc:
        return False
    import gitclaim

    src = list(rows) if rows is not None else list(gitclaim.load_unaccepted(home))
    return str(doc.get("fingerprint") or "") == _row_fingerprint(src)


def plan_covers_rows(home: Path, rows: list[dict]) -> bool:
    p = load_offer_preplan(home)
    if not p:
        return False
    want = "|".join(sorted(row_key(r) for r in rows if isinstance(r, dict)))
    return str(p.get("key_fingerprint") or p.get("fingerprint") or "") == want


def plan_generation(home: Path) -> int:
    p = load_offer_preplan(home) or {}
    return int(p.get("generation") or 0)


def offer_preplan_order(home: Path) -> list[tuple[str, str, str]]:
    doc = load_offer_preplan(home) or {}
    order = doc.get("order")
    if not isinstance(order, list):
        return []
    out: list[tuple[str, str, str]] = []
    for item in order:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            out.append((str(item[0]), str(item[1]), str(item[2])))
    return out


def clear_offer_preplan(home: Path | None = None) -> None:
    with _lock:
        if home is None:
            _MEM.clear()
            return
        _MEM.pop(_home_key(home), None)


def clear_plan(home: Path) -> None:
    clear_offer_preplan(home)


def ordered_rows(home: Path, rows: list[dict]) -> list[dict] | None:
    """Rows in memory-plan order when the plan fingerprint matches ``rows``."""
    p = load_offer_preplan(home)
    if not p or not plan_covers_rows(home, rows):
        return None
    order_keys = p.get("order_keys")
    if not isinstance(order_keys, list) or not order_keys:
        order_keys = [row_key(r) for r in (p.get("ordered_rows") or []) if isinstance(r, dict)]
    by_key = {row_key(r): r for r in rows if isinstance(r, dict)}
    out: list[dict] = []
    for k in order_keys:
        r = by_key.get(str(k))
        if r is not None:
            out.append(r)
    seen = {row_key(r) for r in out}
    for r in rows:
        if isinstance(r, dict) and row_key(r) not in seen:
            out.append(r)
    return out


def order_rows_by_preplan(
    home: Path, rows: list[dict], *, fallback_order: list[dict] | None = None
) -> list[dict]:
    """Return ``rows`` sorted by in-memory plan when fresh; else ``fallback_order`` or input."""
    planned = ordered_rows(home, rows)
    if planned is not None:
        return planned
    if not offer_preplan_fresh(home, rows):
        if fallback_order is not None:
            return list(fallback_order)
        return list(rows)
    plan = offer_preplan_order(home)
    if not plan:
        return list(rows)
    rank: dict[tuple[str, str, str], int] = {}
    for i, (repo, task, ident) in enumerate(plan):
        rank[(repo, task, ident)] = i
        rank[(repo, task, ident.lstrip("#"))] = i

    def sort_key(row: dict) -> tuple[int, str]:
        repo = str(row.get("repo") or "")
        task = str(row.get("task") or "")
        ident = str(row.get("id") or "")
        r = rank.get((repo, task, ident))
        if r is None:
            r = rank.get((repo, task, ident.lstrip("#")))
        if r is None:
            r = 1_000_000
        return (r, ident)

    return sorted(rows, key=sort_key)


def ingest_json_report(home: Path, report: dict | None) -> list[dict]:
    """Ingest ``queue`` or top-level ``unaccepted`` from a /bob/v1/report JSON body."""
    if not isinstance(report, dict):
        return ingest_json_queue(home, [], source="report")
    q = report.get("queue")
    if isinstance(q, dict) and q.get("unaccepted") is not None:
        doc = {"unaccepted": list(q.get("unaccepted") or [])}
        return ingest_json_queue(home, doc, source="report-queue")
    if report.get("unaccepted") is not None:
        return ingest_json_queue(home, report, source="report")
    return ingest_json_queue(home, [], source="report-empty")