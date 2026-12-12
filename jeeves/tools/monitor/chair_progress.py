#!/usr/bin/env python3
"""FR #9900: chair log freshness vs HTTP /health ok (stdout stale class).

Fail-when: local /health reports ok=true while NSSM stdout.log and/or
cmd-trace.log are older than BOB_CHAIR_PROGRESS_MAX_AGE_S (default 30m).
Digest last_digest_write freshness does not excuse stale AppStdout.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from _common import (
    EXIT_FINDING,
    EXIT_OK,
    fetch_live_report,
    live_report_is_fresh,
    non_chair_overlay,
    resolve_homes,
    run_check,
)

BOBCALLBACK_PORT = 7700
CHAIR_PROGRESS_INDEX_FP = "chair_progress_index"
DEFAULT_HEALTH = "http://127.0.0.1:7700/health"
CHAIR_LOG_FRESHNESS_MISSING = (
    "chair_log_freshness_not_found: expected chair_log_freshness.py "
    "under common/scripts or scripts"
)
CHAIR_PROGRESS_INDEX_FP = "chair_progress_index"


def _try_load_chair_log_freshness():
    """FR #11965 / #12177: bounded upward walk; no Path.parents[N]."""
    from _common import try_load_chair_log_freshness_module

    return try_load_chair_log_freshness_module(start=Path(__file__).resolve().parent)


def _load_chair_log_freshness():
    clf = _try_load_chair_log_freshness()
    if clf is None:
        raise FileNotFoundError(CHAIR_LOG_FRESHNESS_MISSING)
    return clf


def _service_state(name: str) -> str:
    if sys.platform != "win32":
        return "skipped"
    try:
        import subprocess

        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-Service -Name '{name}' -ErrorAction SilentlyContinue).Status",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        s = (r.stdout or "").strip()
        return s or "missing"
    except Exception as e:
        return f"error:{type(e).__name__}"


def _port_listening(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def probe_local_health(
    url: str | None = None,
    *,
    timeout_s: float = 5.0,
) -> tuple[bool, dict[str, Any]]:
    """Return (http_ok, body_dict_or_empty). http_ok means HTTP 200."""
    target = (url or os.environ.get("BOB_CHAIR_HEALTH_URL") or DEFAULT_HEALTH).strip()
    try:
        req = urllib.request.Request(
            target,
            method="GET",
            headers={"User-Agent": "BobiverseJeevesMonitor-chair_progress/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            code = int(getattr(resp, "status", None) or resp.getcode() or 0)
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                doc = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                doc = {}
            if not isinstance(doc, dict):
                doc = {}
            return code == 200, doc
    except urllib.error.HTTPError as exc:
        body: dict[str, Any] = {}
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw) if raw.strip() else {}
            if isinstance(parsed, dict):
                body = parsed
        except Exception:
            pass
        return False, body
    except Exception as exc:
        return False, {"progress_reason": f"probe_error:{type(exc).__name__}:{exc}"}


def _resolve_non_chair_overlay(chair: Path, digest: Path) -> dict[str, Any] | None:
    """Mirror health.py overlay retry when the first fetch missed freshness (FR #14495)."""
    overlay = non_chair_overlay(chair, digest, require_missing_queue=False)
    if overlay is not None:
        return overlay
    live = fetch_live_report()
    if not live_report_is_fresh(live):
        return None
    return non_chair_overlay(
        chair,
        digest,
        require_missing_queue=False,
        report=live,
        fetch=False,
    )


def _soft_payload_non_chair(
    *,
    overlay: dict[str, Any] | None,
    svc: str,
    listen: bool,
    health_http_ok: bool,
    health_ok: bool,
    progress_ok: bool,
    reason: str,
    stdout_age: Any,
    cmd_age: Any,
    max_age: Any,
    notes: list[str],
    skipped: str = "chair_not_local",
    snap: dict[str, Any] | None = None,
    fingerprint: str = "",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ok": True,
        "skipped": skipped,
        "services": {"ircJeeves": svc},
        "health_http_ok": health_http_ok,
        "health_ok": health_ok,
        "progress_ok": progress_ok,
        "progress_reason": reason,
        "stdout_age_s": stdout_age,
        "cmd_trace_age_s": cmd_age,
        "progress_max_age_s": max_age,
        "findings": [],
        "notes": notes,
        "marker": "fr9900_chair_progress",
    }
    if fingerprint:
        payload["fingerprint"] = fingerprint
    if snap is not None:
        payload["stdout_path"] = snap.get("stdout_path")
        payload["cmd_trace_path"] = snap.get("cmd_trace_path")
    if overlay:
        payload.update(overlay)
    return payload


def _handle_progress_index_error(
    exc: IndexError,
    *,
    chair: Path,
    digest: Path,
    overlay: dict[str, Any] | None,
    svc: str,
    listen: bool,
    health_http_ok: bool,
    health_ok: bool,
    chair_up: bool,
    notes: list[str],
) -> tuple[dict[str, Any], int]:
    """FR #14157 / #14495: shallow parents[N] must not escape as EXIT 2."""
    ov = overlay or _resolve_non_chair_overlay(chair, digest)
    live = fetch_live_report()
    fresh_live = live_report_is_fresh(live)
    if ov is None and fresh_live:
        ov = non_chair_overlay(
            chair,
            digest,
            require_missing_queue=False,
            report=live,
            fetch=False,
        )
    idx = exc.args[0] if exc.args else "?"
    note = (
        f"chair_progress_index: IndexError {idx} on shallow path "
        f"(FR #14495; fingerprint={CHAIR_PROGRESS_INDEX_FP})"
    )
    notes.append(note)
    if ov is not None or not chair_up or fresh_live:
        notes.append(
            "soft-ok non_chair_overlay after progress_snapshot IndexError "
            f"(FR #14157 class); fingerprint={CHAIR_PROGRESS_INDEX_FP}"
        )
        return (
            _soft_payload_non_chair(
                overlay=ov,
                svc=svc,
                listen=listen,
                health_http_ok=health_http_ok,
                health_ok=health_ok,
                progress_ok=True,
                reason="non_chair_local_logs",
                stdout_age=None,
                cmd_age=None,
                max_age=None,
                notes=notes,
                skipped="non_chair_overlay" if ov else "chair_not_local",
                fingerprint=CHAIR_PROGRESS_INDEX_FP,
            ),
            EXIT_OK,
        )
    findings = [
        (
            "FR #14495 chair_progress shallow index "
            f"(IndexError: {idx}); fingerprint={CHAIR_PROGRESS_INDEX_FP}"
        )
    ]
    return (
        {
            "ok": False,
            "services": {"ircJeeves": svc},
            "health_http_ok": health_http_ok,
            "health_ok": health_ok,
            "findings": findings,
            "notes": notes,
            "fingerprint": CHAIR_PROGRESS_INDEX_FP,
            "marker": "fr9900_chair_progress",
        },
        EXIT_FINDING,
    )


def check(args):
    chair, digest = resolve_homes(args)
    findings: list[str] = []
    notes: list[str] = []
    svc = _service_state("ircJeeves")
    listen = _port_listening(BOBCALLBACK_PORT)
    health_http_ok, health_doc = probe_local_health()
    health_ok = bool(health_doc.get("ok")) if "ok" in health_doc else health_http_ok
    chair_up = svc.lower() == "running" or listen or health_http_ok
    overlay = _resolve_non_chair_overlay(chair, digest)

    try:
        return _check_body(
            chair,
            digest,
            findings,
            notes,
            overlay,
            svc,
            listen,
            health_http_ok,
            health_doc,
            health_ok,
            chair_up,
        )
    except IndexError as exc:
        return _handle_progress_index_error(
            exc,
            chair=chair,
            digest=digest,
            overlay=overlay,
            svc=svc,
            listen=listen,
            health_http_ok=health_http_ok,
            health_ok=health_ok,
            chair_up=chair_up,
            notes=notes,
        )


def _check_body(
    chair: Path,
    digest: Path,
    findings: list[str],
    notes: list[str],
    overlay: dict[str, Any] | None,
    svc: str,
    listen: bool,
    health_http_ok: bool,
    health_doc: dict[str, Any],
    health_ok: bool,
    chair_up: bool,
) -> tuple[dict[str, Any], int]:
    clf = _try_load_chair_log_freshness()
    if clf is None:
        if overlay is not None:
            notes.append(CHAIR_LOG_FRESHNESS_MISSING)
            notes.append(
                "soft-ok non_chair_overlay missing chair_log_freshness helper (FR #14196)"
            )
            return (
                _soft_payload_non_chair(
                    overlay=overlay,
                    svc=svc,
                    listen=listen,
                    health_http_ok=health_http_ok,
                    health_ok=health_ok,
                    progress_ok=True,
                    reason="non_chair_local_logs",
                    stdout_age=None,
                    cmd_age=None,
                    max_age=None,
                    notes=notes,
                    skipped="non_chair_overlay",
                ),
                EXIT_OK,
            )
        if not chair_up:
            notes.append(
                f"soft-ok chair not local (ircJeeves={svc} listen:{BOBCALLBACK_PORT}={listen} "
                f"health_http={health_http_ok}); FR #8579"
            )
            notes.append(CHAIR_LOG_FRESHNESS_MISSING)
            return (
                _soft_payload_non_chair(
                    overlay=overlay,
                    svc=svc,
                    listen=listen,
                    health_http_ok=health_http_ok,
                    health_ok=health_ok,
                    progress_ok=True,
                    reason="chair_not_local",
                    stdout_age=None,
                    cmd_age=None,
                    max_age=None,
                    notes=notes,
                ),
                EXIT_OK,
            )
        raise FileNotFoundError(CHAIR_LOG_FRESHNESS_MISSING)

    try:
        snap = clf.progress_snapshot(chair)
    except IndexError as exc:
        if overlay is not None:
            notes.append(
                "soft-ok non_chair_overlay after progress_snapshot IndexError "
                f"(FR #14157 class); fingerprint={CHAIR_PROGRESS_INDEX_FP}; "
                f"{type(exc).__name__}: {exc}"
            )
            return (
                _soft_payload_non_chair(
                    overlay=overlay,
                    svc=svc,
                    listen=listen,
                    health_http_ok=health_http_ok,
                    health_ok=health_ok,
                    progress_ok=True,
                    reason="non_chair_local_logs",
                    stdout_age=None,
                    cmd_age=None,
                    max_age=None,
                    notes=notes,
                    skipped="non_chair_overlay",
                    fingerprint=CHAIR_PROGRESS_INDEX_FP,
                ),
                EXIT_OK,
            )
        findings.append(
            "FR #14495 chair_progress_index: shallow path IndexError "
            f"({type(exc).__name__}: {exc})"
        )
        return (
            {
                "ok": False,
                "services": {"ircJeeves": svc},
                "health_http_ok": health_http_ok,
                "health_ok": health_ok,
                "progress_ok": False,
                "progress_reason": CHAIR_PROGRESS_INDEX_FP,
                "findings": findings,
                "notes": notes,
                "fingerprint": CHAIR_PROGRESS_INDEX_FP,
                "error": f"{type(exc).__name__}: {exc}",
                "marker": "fr9900_chair_progress",
            },
            EXIT_FINDING,
        )

    # Prefer /health progress fields when present; else local snapshot.
    if health_doc.get("progress_ok") is not None:
        progress_ok = bool(health_doc.get("progress_ok"))
        reason = str(health_doc.get("progress_reason") or snap.get("progress_reason") or "")
        stdout_age = health_doc.get("stdout_age_s", snap.get("stdout_age_s"))
        cmd_age = health_doc.get("cmd_trace_age_s", snap.get("cmd_trace_age_s"))
        max_age = health_doc.get("progress_max_age_s", snap.get("progress_max_age_s"))
    else:
        progress_ok = bool(snap.get("progress_ok"))
        reason = str(snap.get("progress_reason") or "")
        stdout_age = snap.get("stdout_age_s")
        cmd_age = snap.get("cmd_trace_age_s")
        max_age = snap.get("progress_max_age_s")

    if not chair_up:
        notes.append(
            f"soft-ok chair not local (ircJeeves={svc} listen:{BOBCALLBACK_PORT}={listen} "
            f"health_http={health_http_ok}); FR #8579"
        )
        return (
            _soft_payload_non_chair(
                overlay=overlay,
                svc=svc,
                listen=listen,
                health_http_ok=health_http_ok,
                health_ok=health_ok,
                progress_ok=progress_ok,
                reason=reason,
                stdout_age=stdout_age,
                cmd_age=cmd_age,
                max_age=max_age,
                notes=notes,
                snap=snap,
            ),
            EXIT_OK,
        )

    if overlay is not None:
        notes.append(
            "soft-ok non_chair_overlay with fresh live report; "
            "local stdout/cmd-trace not chair truth (FR #14157)"
        )
        return (
            _soft_payload_non_chair(
                overlay=overlay,
                svc=svc,
                listen=listen,
                health_http_ok=health_http_ok,
                health_ok=health_ok,
                progress_ok=progress_ok,
                reason=reason,
                stdout_age=stdout_age,
                cmd_age=cmd_age,
                max_age=max_age,
                notes=notes,
                skipped="non_chair_overlay",
                snap=snap,
            ),
            EXIT_OK,
        )

    # Fail-when: health green + stale logs (FR #8781 / #9900 class).
    if health_ok and not progress_ok and reason == "stale_logs":
        findings.append(
            "FR #9900 chair-progress: /health ok=true but stdout/cmd-trace stale "
            f"(stdout_age_s={stdout_age} cmd_trace_age_s={cmd_age} "
            f"max={max_age}; digest write does not prove AppStdout progress)"
        )
    elif not progress_ok and reason == "stale_logs" and chair_up:
        # Chair up but /health ok false/unknown — still surface stale logs.
        findings.append(
            "FR #9900 chair-progress: stdout/cmd-trace stale while ircJeeves/"
            f":{BOBCALLBACK_PORT} up (stdout_age_s={stdout_age} "
            f"cmd_trace_age_s={cmd_age} max={max_age})"
        )
    elif reason == "no_log_files":
        notes.append("no stdout.log / cmd-trace.log present; cannot measure progress")

    ok = not findings
    return (
        {
            "ok": ok,
            "services": {"ircJeeves": svc},
            "health_http_ok": health_http_ok,
            "health_ok": health_ok,
            "progress_ok": progress_ok,
            "progress_reason": reason,
            "stdout_age_s": stdout_age,
            "cmd_trace_age_s": cmd_age,
            "progress_max_age_s": max_age,
            "stdout_path": snap.get("stdout_path"),
            "cmd_trace_path": snap.get("cmd_trace_path"),
            "findings": findings,
            "notes": notes,
            "marker": "fr9900_chair_progress",
        },
        EXIT_OK if ok else EXIT_FINDING,
    )


def _check_guard_index_error(args):
    """Return JSON findings for shallow-path IndexError (FR #14495), not exit 2."""
    try:
        return check(args)
    except IndexError as exc:
        chair, digest = resolve_homes(args)
        findings: list[str] = [
            "FR #14495 chair_progress_index: shallow path IndexError "
            f"({type(exc).__name__}: {exc})"
        ]
        notes: list[str] = []
        overlay = non_chair_overlay(chair, digest, require_missing_queue=False)
        svc = _service_state("ircJeeves")
        listen = _port_listening(BOBCALLBACK_PORT)
        health_http_ok, health_doc = probe_local_health()
        health_ok = bool(health_doc.get("ok")) if "ok" in health_doc else health_http_ok
        if overlay is not None:
            notes.append(
                "soft-ok non_chair_overlay after IndexError "
                f"(FR #14495 / #14157 class); {type(exc).__name__}: {exc}"
            )
            return (
                _soft_payload_non_chair(
                    overlay=overlay,
                    svc=svc,
                    listen=listen,
                    health_http_ok=health_http_ok,
                    health_ok=health_ok,
                    progress_ok=True,
                    reason="non_chair_local_logs",
                    stdout_age=None,
                    cmd_age=None,
                    max_age=None,
                    notes=notes,
                    skipped="non_chair_overlay",
                ),
                EXIT_OK,
            )
        return (
            {
                "ok": False,
                "services": {"ircJeeves": svc},
                "health_http_ok": health_http_ok,
                "health_ok": health_ok,
                "progress_ok": False,
                "progress_reason": CHAIR_PROGRESS_INDEX_FP,
                "findings": findings,
                "notes": notes,
                "fingerprint": CHAIR_PROGRESS_INDEX_FP,
                "error": f"{type(exc).__name__}: {exc}",
                "marker": "fr9900_chair_progress",
            },
            EXIT_FINDING,
        )


def main(argv=None) -> int:
    return run_check(
        "chair_progress",
        "Chair log freshness vs /health ok (FR #9900; exit 0/1/2)",
        _check_guard_index_error,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
