#!/usr/bin/env python3
"""POST /bob/v1/airc/<kind> Priority snapshot ingest (FR #14731)."""
from __future__ import annotations

import json
import re
from typing import Any

from airc_store import (
    AIRC_PREFIX,
    insert_columns_row,
    insert_formlinks_row,
    insert_steps_row,
    insert_triggers_row,
    open_airc_store,
    trigger_code_hash,
    upsert_exec_row,
    upsert_installation,
    upsert_trigger_code,
)

KINDS = frozenset(
    {
        "procedure",
        "form",
        "interface",
        "report",
        "action",
        "include",
        "triggers",
        "columns",
        "steps",
        "links",
    }
)

EXEC_KINDS = frozenset({"procedure", "form", "interface", "report", "action", "include"})
DEFAULT_TYPE = {
    "procedure": "P",
    "form": "F",
    "interface": "I",
    "report": "R",
    "action": "A",
    "include": "N",
}

_FORBIDDEN_KEYS = frozenset({"stack"})
_URL_RE = re.compile(r"^https?://", re.I)


def is_airc_post_route(route: str) -> bool:
    if not route.startswith(AIRC_PREFIX):
        return False
    kind = route[len(AIRC_PREFIX) :].strip("/").lower()
    return kind in KINDS and "/" not in kind


def _kind_from_route(route: str) -> str:
    return route[len(AIRC_PREFIX) :].strip("/").lower()


def _err(msg: str) -> str:
    return str(msg or "error").strip()[:64] or "error"


def _response(err: str = "") -> tuple[int, bytes]:
    body = json.dumps({"error": err}, separators=(",", ":")).encode("utf-8")
    return (400 if err else 200), body


def _parse_body(body: bytes | str) -> dict[str, Any] | None:
    raw = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else (body or "")
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _validate_common(payload: dict[str, Any]) -> str:
    if any(k in payload for k in _FORBIDDEN_KEYS):
        return _err("stack not allowed")
    url = str(payload.get("installation_url") or "").strip()
    if not url or not _URL_RE.match(url):
        return _err("bad installation_url")
    if not str(payload.get("snapshot_at") or "").strip():
        return _err("snapshot_at required")
    if not str(payload.get("taken_by") or "").strip():
        return _err("taken_by required")
    return ""


def _require_int(payload: dict[str, Any], key: str) -> tuple[int | None, str]:
    raw = payload.get(key)
    if raw is None or str(raw).strip() == "":
        return None, _err(f"{key} required")
    try:
        return int(raw), ""
    except (TypeError, ValueError):
        return None, _err(f"bad {key}")


def apply_kind(kind: str, payload: dict[str, Any]) -> str:
    """Persist one envelope. Returns empty string on success or error text (<=64)."""
    err = _validate_common(payload)
    if err:
        return err
    url = str(payload["installation_url"]).strip()

    with open_airc_store() as store:
        if store is None:
            return _err("database unconfigured")
        conn = store.raw
        backend = store.backend
        try:
            upsert_installation(conn, backend, url)
            if kind in EXEC_KINDS:
                ex, why = _require_int(payload, "exec")
                if why:
                    return why
                row = {
                    "installation_url": url,
                    "exec": ex,
                    "ename": payload.get("ename"),
                    "type": str(payload.get("type") or DEFAULT_TYPE.get(kind) or ""),
                    "title": payload.get("title"),
                    "tname": payload.get("tname"),
                    "snapshot_at": str(payload["snapshot_at"]).strip(),
                    "taken_by": str(payload["taken_by"]).strip(),
                }
                upsert_exec_row(conn, backend, row)
            elif kind == "columns":
                ex, why = _require_int(payload, "exec")
                if why:
                    return why
                col_id, why2 = _require_int(payload, "column_id")
                if why2 and payload.get("column") is not None:
                    col_id, why2 = _require_int(payload, "column")
                if why2:
                    return why2
                insert_columns_row(
                    conn,
                    backend,
                    {
                        "installation_url": url,
                        "exec": ex,
                        "column_id": col_id,
                        "name": payload.get("name") or payload.get("colname"),
                        "snapshot_at": str(payload["snapshot_at"]).strip(),
                        "taken_by": str(payload["taken_by"]).strip(),
                    },
                )
            elif kind == "triggers":
                form, why = _require_int(payload, "form")
                if why:
                    return why
                trig, why = _require_int(payload, "trig")
                if why:
                    return why
                body = payload.get("body")
                tcid = str(payload.get("trigger_code_id") or "").strip()
                if body is not None and str(body).strip():
                    if not tcid:
                        tcid = trigger_code_hash(str(body))
                    upsert_trigger_code(conn, backend, tcid, str(body))
                elif tcid and payload.get("trigger_code_body"):
                    upsert_trigger_code(conn, backend, tcid, str(payload["trigger_code_body"]))
                insert_triggers_row(
                    conn,
                    backend,
                    {
                        "installation_url": url,
                        "form": form,
                        "trig": trig,
                        "textline": payload.get("textline") or 0,
                        "trigname": payload.get("trigname"),
                        "incform": payload.get("incform") or 0,
                        "trigger_code_id": tcid,
                        "snapshot_at": str(payload["snapshot_at"]).strip(),
                        "taken_by": str(payload["taken_by"]).strip(),
                    },
                )
            elif kind == "links":
                form, why = _require_int(payload, "form")
                if why:
                    return why
                linkno, why = _require_int(payload, "linkno")
                if why and payload.get("link") is not None:
                    linkno, why = _require_int(payload, "link")
                if why:
                    return why
                exec_link, why = _require_int(payload, "exec_link")
                if why:
                    exec_link, why = _require_int(payload, "exec")
                if why:
                    return why
                insert_formlinks_row(
                    conn,
                    backend,
                    {
                        "installation_url": url,
                        "form": form,
                        "linkno": linkno,
                        "exec_link": exec_link,
                        "snapshot_at": str(payload["snapshot_at"]).strip(),
                        "taken_by": str(payload["taken_by"]).strip(),
                    },
                )
            elif kind == "steps":
                ex, why = _require_int(payload, "exec")
                if why:
                    return why
                step, why = _require_int(payload, "step")
                if why:
                    return why
                insert_steps_row(
                    conn,
                    backend,
                    {
                        "installation_url": url,
                        "exec": ex,
                        "step": step,
                        "title": payload.get("title"),
                        "snapshot_at": str(payload["snapshot_at"]).strip(),
                        "taken_by": str(payload["taken_by"]).strip(),
                    },
                )
            else:
                return _err("unknown kind")
        except Exception:
            return _err("database error")
    return ""


def handle_airc_post(route: str, body: bytes | str) -> tuple[int, bytes]:
    if not is_airc_post_route(route):
        return 404, b""
    kind = _kind_from_route(route)
    if len(body or b"") > 1024 * 1024:
        return 413, json.dumps({"error": "too large"}, separators=(",", ":")).encode("utf-8")
    payload = _parse_body(body)
    if payload is None:
        return _response(_err("invalid json"))
    err = apply_kind(kind, payload)
    return _response(err)