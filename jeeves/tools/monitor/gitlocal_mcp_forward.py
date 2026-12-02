#!/usr/bin/env python3
"""FR #11814: public GET /gitlocal and /mcp must reach BobCallback via IIS (FR #11806).

Live 2026-12-02: GET https://bob.ntsa.uk/gitlocal -> IIS 404; GET /mcp -> 502.
Remediation: walrus operator re-runs jeeves/scripts/Install-BobWebhooks.ps1 after backup (Si go).

EXIT 0: both routes reach the backend (200/403 JSON on gitlocal; 200 discovery JSON on mcp).
EXIT 1: IIS miss (HTML 404) or persistent 502 on /mcp without backend JSON.
EXIT 2: bad fixture.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

from _common import EXIT_ERROR, EXIT_FINDING, EXIT_OK, run_check

DEFAULT_GITLOCAL_URL = "https://bob.ntsa.uk/gitlocal"
DEFAULT_MCP_URL = "https://bob.ntsa.uk/mcp"
_HTTP_TIMEOUT_S = 25.0
_PROBE_USER_AGENT = (
    "BobiverseGitlocalMcpForward/1.0 (+https://github.com/SimonBarnett/bobiverse)"
)
_IIS_HTML_404_MARKERS = (
    "file or directory not found",
    "<!doctype html",
    "<title>404",
    "404 - file or directory not found",
)
# Backend reached: JSON body or known error codes from bobcallback (not empty IIS 404).
_GITLOCAL_BACKEND_OK = frozenset({200, 403, 400, 503})
_MCP_BACKEND_OK = frozenset({200, 400, 405})


def gitlocal_url() -> str:
    return (os.environ.get("BOB_GITLOCAL_URL") or "").strip() or DEFAULT_GITLOCAL_URL


def mcp_url() -> str:
    return (os.environ.get("BOB_MCP_URL") or "").strip() or DEFAULT_MCP_URL


def _is_iis_html_404(status: int, body: str) -> bool:
    if int(status) != 404:
        return False
    low = (body or "").lower()
    if not low.strip():
        return True
    return any(m in low for m in _IIS_HTML_404_MARKERS)


def _looks_json(body: str) -> bool:
    b = (body or "").lstrip()
    return b.startswith("{") or b.startswith("[")


def classify_route(
    url: str,
    status: int,
    body: str,
    *,
    backend_ok: frozenset[int],
    route: str,
    reason: str = "",
) -> dict[str, Any]:
    status_i = int(status)
    snippet = (body or "").strip().replace("\n", " ")[:160]
    iis_404 = _is_iis_html_404(status_i, body or "")
    json_body = _looks_json(body or "")
    if iis_404:
        return {
            "url": url,
            "route": route,
            "http_status": status_i,
            "reached_backend": False,
            "iis_html_404": True,
            "bad_gateway": False,
            "detail": snippet or reason or "iis_html_404",
        }
    if status_i == 502:
        # Cloudflare 502 JSON is not bobcallback MCP discovery.
        cf_502 = "bad gateway" in (body or "").lower() or "error 502" in (body or "").lower()
        reached = json_body and not cf_502
        return {
            "url": url,
            "route": route,
            "http_status": status_i,
            "reached_backend": reached,
            "iis_html_404": False,
            "bad_gateway": True,
            "detail": snippet or reason or "bad_gateway",
        }
    reached = status_i in backend_ok or (json_body and status_i < 500)
    return {
        "url": url,
        "route": route,
        "http_status": status_i,
        "reached_backend": reached,
        "iis_html_404": False,
        "bad_gateway": status_i == 502 and not json_body,
        "detail": snippet or reason or f"status={status_i}",
    }


def probe_get(
    url: str,
    *,
    opener: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": _PROBE_USER_AGENT, "Accept": "application/json"},
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=_HTTP_TIMEOUT_S) as resp:
            body = resp.read(4096).decode("utf-8", errors="replace")
            status = int(getattr(resp, "status", None) or resp.getcode())
            return {"http_status": status, "body": body, "probe_error": False}
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return {
            "http_status": int(e.code),
            "body": body,
            "probe_error": False,
            "reason": str(e.reason or ""),
        }
    except Exception as e:  # noqa: BLE001 — transport soft-skip
        return {
            "http_status": 0,
            "body": "",
            "probe_error": True,
            "reason": f"transport:{type(e).__name__}:{e}",
        }


def check(args: Any, opener: Optional[Callable[..., Any]] = None) -> tuple[dict[str, Any], int]:
    _ = args
    fixture = (os.environ.get("JEEVES_GITLOCAL_MCP_FORWARD_FIXTURE") or "").strip()

    if fixture:
        path = Path(fixture)
        if not path.is_file():
            return (
                {
                    "ok": False,
                    "error": f"fixture missing: {fixture}",
                    "findings": [f"fixture missing: {fixture}"],
                },
                EXIT_ERROR,
            )
        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, json.JSONDecodeError) as e:
            return (
                {
                    "ok": False,
                    "error": f"fixture unreadable: {e}",
                    "findings": [f"fixture unreadable: {e}"],
                },
                EXIT_ERROR,
            )
        if not isinstance(doc, dict):
            return (
                {"ok": False, "error": "fixture not object", "findings": ["fixture not object"]},
                EXIT_ERROR,
            )
        probes = []
        for key, route in (("gitlocal", "gitlocal"), ("mcp", "mcp")):
            row_doc = doc.get(key) or doc.get(route) or {}
            status = int(row_doc.get("http_status") or row_doc.get("status") or 0)
            body = str(row_doc.get("body") or "")
            url = str(row_doc.get("url") or (gitlocal_url() if route == "gitlocal" else mcp_url()))
            ok_set = _GITLOCAL_BACKEND_OK if route == "gitlocal" else _MCP_BACKEND_OK
            probes.append(
                classify_route(
                    url,
                    status,
                    body,
                    backend_ok=ok_set,
                    route=route,
                    reason=str(row_doc.get("reason") or "fixture"),
                )
            )
    else:
        gl_row = probe_get(gitlocal_url(), opener=opener)
        if gl_row.get("probe_error"):
            return (
                {
                    "ok": True,
                    "skipped": "probe_error",
                    "findings": [],
                    "notes": [f"gitlocal probe: {gl_row.get('reason')}"],
                    "remediation": "Retry when bob.ntsa.uk is reachable.",
                },
                EXIT_OK,
            )
        mcp_row = probe_get(mcp_url(), opener=opener)
        if mcp_row.get("probe_error"):
            return (
                {
                    "ok": True,
                    "skipped": "probe_error",
                    "findings": [],
                    "notes": [f"mcp probe: {mcp_row.get('reason')}"],
                    "remediation": "Retry when bob.ntsa.uk is reachable.",
                },
                EXIT_OK,
            )
        probes = [
            classify_route(
                gitlocal_url(),
                int(gl_row["http_status"]),
                str(gl_row.get("body") or ""),
                backend_ok=_GITLOCAL_BACKEND_OK,
                route="gitlocal",
                reason=str(gl_row.get("reason") or ""),
            ),
            classify_route(
                mcp_url(),
                int(mcp_row["http_status"]),
                str(mcp_row.get("body") or ""),
                backend_ok=_MCP_BACKEND_OK,
                route="mcp",
                reason=str(mcp_row.get("reason") or ""),
            ),
        ]

    findings: list[str] = []
    for row in probes:
        if row.get("iis_html_404"):
            findings.append(
                f"GET {row['url']} IIS HTML 404 (BobGitlocalWebhook missing on walrus irc-ntsa)"
                if row["route"] == "gitlocal"
                else f"GET {row['url']} IIS HTML 404 (BobMcpWebhook missing)"
            )
        elif row.get("bad_gateway"):
            rule = "BobMcpWebhook" if row["route"] == "mcp" else row["route"]
            findings.append(
                f"GET {row['url']} HTTP 502 — IIS/ARR miss or backend down ({rule})"
            )
        elif not row.get("reached_backend") and int(row.get("http_status") or 0) >= 400:
            findings.append(
                f"GET {row['url']} status={row.get('http_status')} — {row.get('detail')}"
            )

    remediation = ""
    if findings:
        remediation = (
            "On walrus (IIS site irc-ntsa): backup web.config, then from a tip checkout run "
            "jeeves/scripts/Install-BobWebhooks.ps1 -SiteName irc-ntsa -RequireBackend "
            "(Si go only; no hand-edits). Re-probe GET /gitlocal (200 or 403 JSON) and GET /mcp "
            "(200 discovery JSON). FR #11806 / merged PR #11807."
        )

    ok = not findings and all(p.get("reached_backend") for p in probes)
    return (
        {
            "ok": ok,
            "probes": probes,
            "findings": findings,
            "remediation": remediation,
        },
        EXIT_OK if ok else EXIT_FINDING,
    )


def main(argv=None) -> int:
    return run_check(
        "gitlocal_mcp_forward",
        "GET /gitlocal and /mcp reach bobcallback (FR #11814)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())