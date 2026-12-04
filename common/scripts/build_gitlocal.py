"""FR #13152: /gitlocal stores a workflow_run and serves it on GET.

This store does not POST to the chair and does not open gitjobs SQL.
"""
from __future__ import annotations

import json
from typing import Any

BUILD_PATH = "/gitlocal/build"
_ROWS: dict[str, dict[str, str]] = {}
_CATALOG: list[dict[str, str]] = []


def reset() -> None:
    _ROWS.clear()
    _CATALOG.clear()


def set_catalog(rows: list[dict[str, str]]) -> None:
    """Rows with ``code`` and ``yml`` (workflow path is matched inside yml)."""
    _CATALOG.clear()
    _CATALOG.extend(rows)


def _code_for_path(path: str) -> str:
    text = (path or "").replace("\\", "/")
    for row in _CATALOG:
        yml = str(row.get("yml") or "").replace("\\", "/")
        code = str(row.get("code") or "").strip()
        if code and text and text in yml:
            return code
    return ""


def apply_workflow_run(doc: dict[str, Any]) -> dict[str, str] | None:
    wr = doc.get("workflow_run")
    if not isinstance(wr, dict):
        return None
    path = str(wr.get("path") or "")
    code = _code_for_path(path) or str(wr.get("code") or "").strip()
    if not code:
        return None
    row = {
        "code": code,
        "build_id": code,
        "status": str(wr.get("status") or ""),
        "conclusion": str(wr.get("conclusion") or ""),
        "html_url": str(wr.get("html_url") or ""),
        "fail_log": str(wr.get("fail_log") or doc.get("FailLog") or ""),
        "head_sha": str(wr.get("head_sha") or ""),
        "name": str(wr.get("name") or ""),
        "fix_state": str(wr.get("fix_state") or ""),
    }
    _ROWS[code] = row
    return row


def row_for(code: str) -> dict[str, str] | None:
    return _ROWS.get((code or "").strip())


def rows() -> list[dict[str, str]]:
    return list(_ROWS.values())


def handle(verb: str, path: str, body: bytes | str) -> tuple[int, bytes] | None:
    """Return a response for /gitlocal/build, or None when this is not that route."""
    from urllib.parse import parse_qs, urlsplit

    route = urlsplit(path).path.rstrip("/") or "/"
    if route != BUILD_PATH:
        return None
    method = (verb or "").upper()
    if method == "POST":
        raw = body.decode("utf-8") if isinstance(body, bytes) else body
        try:
            doc = json.loads(raw or "{}")
        except json.JSONDecodeError:
            return 400, b'{"error":"bad_json"}'
        if not isinstance(doc, dict):
            return 400, b'{"error":"bad_json"}'
        stored = apply_workflow_run(doc)
        if stored is None:
            return 400, b'{"error":"no_build"}'
        return 200, json.dumps({"ok": True, "build": stored}, separators=(",", ":")).encode()
    if method == "GET":
        qs = parse_qs(urlsplit(path).query)
        code = (qs.get("code") or [""])[-1]
        if code:
            row = row_for(code)
            if row is None:
                return 404, b'{"error":"not_found"}'
            return 200, json.dumps({"build": row}, separators=(",", ":")).encode()
        return 200, json.dumps({"builds": rows()}, separators=(",", ":")).encode()
    return 405, b'{"error":"method_not_allowed"}'
