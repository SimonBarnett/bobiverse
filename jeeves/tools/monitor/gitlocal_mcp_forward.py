#!/usr/bin/env python3
"""FR #11814 / #13199 / #14115: public GET /gitlocal and /mcp must reach walrus backends.

Live 2026-12-02: GET https://bob.ntsa.uk/gitlocal -> IIS 404; GET /mcp -> 502
(IIS rule miss). Live 2026-12-04/08: GET /mcp -> 502 while BobDagMcp task was Ready
(not Running) — seats GIVEUP skill-dag-mcp-down. On the live chair host only,
Start-ScheduledTask BobDagMcp (FR #13199); non-chair monitor overlay reports
bob_dag_mcp_down without WinRM heal (FR #14115). IIS rule gaps still use
Install-BobWebhooks.ps1 (FR #11814).

EXIT 0: both routes reach the backend (200/403 JSON on gitlocal; 200 discovery JSON on mcp).
EXIT 1: IIS miss (HTML 404) or persistent 502 on /mcp without backend JSON.
EXIT 2: bad fixture.

Env:
  BOB_DAG_MCP_AUTO=0   detect-only (default 1 = Start-ScheduledTask BobDagMcp / WinRM)
  JEEVES_GITLOCAL_MCP_FORWARD_FIXTURE=/path/to.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

from _common import (
    EXIT_ERROR,
    EXIT_FINDING,
    EXIT_OK,
    non_chair_overlay,
    resolve_homes,
    run_check,
)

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


def auto_heal_bob_dag_mcp_enabled(env: Optional[dict] = None) -> bool:
    """FR #13199: default ON — Start BobDagMcp when public /mcp is 502."""
    env = os.environ if env is None else env
    raw = (env.get("BOB_DAG_MCP_AUTO") or "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def heal_bob_dag_mcp_local() -> dict[str, Any]:
    """Start scheduled task BobDagMcp when present. Never Ergo/BobIrcd."""
    if sys.platform != "win32":
        return {"ok": False, "skipped": "non_win32", "actions": []}
    actions: list[str] = []
    try:
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    "$ErrorActionPreference='Continue'; "
                    "$t=Get-ScheduledTask -TaskName 'BobDagMcp' -ErrorAction SilentlyContinue; "
                    "if (-not $t) { 'no_task'; exit 0 }; "
                    "if ($t.State -ne 'Running') { "
                    "  Start-ScheduledTask -TaskName 'BobDagMcp'; "
                    "  Start-Sleep -Seconds 2; "
                    "  'schtasks_start' "
                    "} else { 'already_running' }"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        out = (r.stdout or "").strip()
        if out:
            actions.append(out.splitlines()[-1].strip())
        token = actions[-1] if actions else ""
        ok = token in ("schtasks_start", "already_running")
        return {"ok": ok, "actions": actions, "rc": r.returncode, "token": token}
    except Exception as exc:  # noqa: BLE001 — heal soft-fail
        return {"ok": False, "error": f"{type(exc).__name__}:{exc}", "actions": actions}


def heal_bob_dag_mcp_walrus_winrm() -> dict[str, Any]:
    """FR #13199: from a non-walrus monitor host, Start BobDagMcp via WinRM helper."""
    if sys.platform != "win32":
        return {"ok": False, "skipped": "non_win32"}
    # jeeves/tools/monitor/*.py -> jeeves/scripts/
    script = Path(__file__).resolve().parents[2] / "scripts" / "Start-BobDagMcpWalrusWinRm.ps1"
    if not script.is_file():
        return {"ok": False, "skipped": "winrm_helper_missing", "path": str(script)}
    try:
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        payload: dict[str, Any] = {
            "ok": r.returncode == 0,
            "rc": r.returncode,
            "stdout": out[-500:],
            "stderr": err[-300:],
        }
        try:
            if out:
                payload["json"] = json.loads(out.splitlines()[-1])
                payload["ok"] = bool(payload["json"].get("ok"))
        except (ValueError, json.JSONDecodeError):
            pass
        return payload
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}:{exc}"}


def heal_bob_dag_mcp() -> dict[str, Any]:
    """Local Start-ScheduledTask first; WinRM to walrus when no local task."""
    local = heal_bob_dag_mcp_local()
    if local.get("ok") or local.get("token") == "already_running":
        return {"ok": True, "local": local, "mode": "local"}
    if local.get("token") == "no_task" or local.get("skipped") == "non_win32":
        remote = heal_bob_dag_mcp_walrus_winrm()
        return {
            "ok": bool(remote.get("ok")),
            "local": local,
            "remote": remote,
            "mode": "winrm",
        }
    return {"ok": bool(local.get("ok")), "local": local, "mode": "local"}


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
    fixture = (os.environ.get("JEEVES_GITLOCAL_MCP_FORWARD_FIXTURE") or "").strip()
    overlay_meta: dict[str, Any] | None = None
    if not fixture:
        chair, digest = resolve_homes(args)
        overlay_meta = non_chair_overlay(chair, digest, require_missing_queue=False)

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

    heal: dict[str, Any] = {}
    notes: list[str] = []
    mcp_down = any(
        p.get("route") == "mcp" and (p.get("bad_gateway") or not p.get("reached_backend"))
        for p in probes
    )
    # FR #13199 / #14115: chair host only — Start BobDagMcp locally; overlay reports only.
    if (
        mcp_down
        and auto_heal_bob_dag_mcp_enabled()
        and not fixture
        and not getattr(args, "dry_run", False)
        and not overlay_meta
    ):
        heal = heal_bob_dag_mcp_local()
        if heal.get("ok"):
            heal["mode"] = "local"
            time.sleep(1.5)
            mcp_row = probe_get(mcp_url(), opener=opener)
            if not mcp_row.get("probe_error"):
                healed = classify_route(
                    mcp_url(),
                    int(mcp_row["http_status"]),
                    str(mcp_row.get("body") or ""),
                    backend_ok=_MCP_BACKEND_OK,
                    route="mcp",
                    reason=str(mcp_row.get("reason") or "post_heal"),
                )
                probes = [p for p in probes if p.get("route") != "mcp"] + [healed]
                findings = [
                    f
                    for f in findings
                    if "BobMcpWebhook" not in f and "/mcp" not in f.lower()
                ]
                for row in probes:
                    if row.get("route") != "mcp":
                        continue
                    if row.get("bad_gateway"):
                        findings.append(
                            f"GET {row['url']} HTTP 502 — IIS/ARR miss or backend down (BobMcpWebhook)"
                        )
                    elif not row.get("reached_backend") and int(row.get("http_status") or 0) >= 400:
                        findings.append(
                            f"GET {row['url']} status={row.get('http_status')} — {row.get('detail')}"
                        )
    elif mcp_down and overlay_meta:
        notes.append(
            "FR #14115 non-chair overlay: report bob_dag_mcp_down; chair host "
            "Start-ScheduledTask BobDagMcp heals public GET /mcp"
        )

    remediation = ""
    if findings:
        mcp_still = any(p.get("route") == "mcp" and not p.get("reached_backend") for p in probes)
        gitlocal_still = any(
            p.get("route") == "gitlocal" and not p.get("reached_backend") for p in probes
        )
        bits = []
        if mcp_still:
            bits.append(
                "FR #13199/#14115: on the chair host Start-ScheduledTask BobDagMcp; "
                "operator WinRM helper jeeves/scripts/Start-BobDagMcpWalrusWinRm.ps1; "
                "re-probe GET /mcp 200 discovery JSON."
            )
        if gitlocal_still or (mcp_still and not heal.get("ok")):
            bits.append(
                "On walrus (IIS site irc-ntsa): backup web.config, then from a tip checkout run "
                "jeeves/scripts/Install-BobWebhooks.ps1 -SiteName irc-ntsa -RequireBackend "
                "(Si go only; no hand-edits). Re-probe GET /gitlocal (200 or 403 JSON) and GET /mcp "
                "(200 discovery JSON). FR #11806 / #11814 / merged PR #11807."
            )
        remediation = " ".join(bits)

    fingerprints: list[str] = []
    if any(p.get("route") == "mcp" and p.get("bad_gateway") for p in probes):
        fingerprints.append("bob_dag_mcp_down")
    if any(p.get("route") == "gitlocal" and p.get("iis_html_404") for p in probes):
        fingerprints.append("gitlocal_iis_404")

    ok = not findings and all(p.get("reached_backend") for p in probes)
    if heal.get("ok") and ok:
        notes.append("FR #13199 BobDagMcp heal restored public GET /mcp HTTP 200")
    return (
        {
            "ok": ok,
            "probes": probes,
            "findings": findings,
            "remediation": remediation,
            "heal": heal,
            "fingerprints": fingerprints,
            "notes": notes,
            "overlay": overlay_meta or {},
        },
        EXIT_OK if ok else EXIT_FINDING,
    )


def main(argv=None) -> int:
    return run_check(
        "gitlocal_mcp_forward",
        "GET /gitlocal and /mcp reach backends; chair heals BobDagMcp on 502 (FR #11814/#13199/#14115)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())