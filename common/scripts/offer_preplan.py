"""FR #10996: in-memory offerable plan from ingested JSON before !bored.

Jeeves reads this plan on the offer path (no SQL). JSON ingest / chair start
rebuilds the plan; ``offer_focus_top`` uses it for ordering and zero-GitHub
freshness when the fingerprint matches the current unaccepted set.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Per normalized chair home: {fingerprint, order, ts}
_MEM: dict[str, dict[str, Any]] = {}


def _home_key(home: Path) -> str:
    try:
        return str(Path(home).expanduser().resolve())
    except OSError:
        return str(Path(home).expanduser())


def _row_fingerprint(rows: list[dict]) -> str:
    parts = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        parts.append(
            f"{r.get('repo')}|{r.get('task')}|{str(r.get('id') or '').lstrip('#')}"
        )
    return "|".join(sorted(parts))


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


def rebuild_offer_preplan(home: Path, rows: list[dict] | None = None) -> list[dict]:
    """Rebuild in-memory plan from unaccepted rows (no GitHub, no SQL)."""
    import gitclaim

    src = list(rows) if rows is not None else list(gitclaim.load_unaccepted(home))
    import focus_ignore as fi

    ordered = fi.sort_unaccepted_rows(home, src)
    key = _home_key(home)
    _MEM[key] = {
        "v": 1,
        "fingerprint": _row_fingerprint(src),
        "order": _ordered_row_keys(home, src),
        "ordered_rows": ordered,
    }
    return ordered


def ingest_queue_json(home: Path, doc: dict | None) -> list[dict]:
    """Ingest a queue-shaped JSON document and rebuild the memory plan."""
    if not isinstance(doc, dict):
        return rebuild_offer_preplan(home, [])
    rows = doc.get("unaccepted")
    if not isinstance(rows, list):
        rows = []
    return rebuild_offer_preplan(home, [r for r in rows if isinstance(r, dict)])


def ingest_queue_json_text(home: Path, raw: str) -> list[dict]:
    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, ValueError, TypeError):
        doc = {}
    return ingest_queue_json(home, doc if isinstance(doc, dict) else {})


def load_offer_preplan(home: Path) -> dict[str, Any] | None:
    return _MEM.get(_home_key(home))


def offer_preplan_fresh(home: Path, rows: list[dict] | None = None) -> bool:
    doc = load_offer_preplan(home)
    if not doc:
        return False
    import gitclaim

    src = list(rows) if rows is not None else list(gitclaim.load_unaccepted(home))
    return str(doc.get("fingerprint") or "") == _row_fingerprint(src)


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
    if home is None:
        _MEM.clear()
        return
    _MEM.pop(_home_key(home), None)


def order_rows_by_preplan(
    home: Path, rows: list[dict], *, fallback_order: list[dict] | None = None
) -> list[dict]:
    """Return ``rows`` sorted by in-memory plan when fresh; else ``fallback_order`` or input."""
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