#!/usr/bin/env python3
"""FR #14342: chair ``outbox.txt.pos`` frozen while body grows (shop-wire no-op).

Fail-when: pending bytes in Jeeves outbox and the canonical ``*.pos`` cursor has
been stale longer than ``BOB_OUTBOX_STALL_S`` (default 90s) while ``ircJeeves``
is Running locally. Distinct from FR #9871 cmd-trace stall and FR #14187 bob-ear
outbox stall on fleet shops.
"""
from __future__ import annotations

import socket
import sys
import time
from pathlib import Path
from typing import Any

from _common import (
    EXIT_ERROR,
    EXIT_FINDING,
    EXIT_OK,
    ensure_script_dir_on_path,
    non_chair_overlay,
    resolve_homes,
    run_check,
)

BOBCALLBACK_PORT = 7700
CHAIR_LOG_FRESHNESS_MISSING = (
    "chair_log_freshness_not_found: expected chair_log_freshness.py "
    "under common/scripts or scripts"
)


def ordered_restart_allowed(*, overlay: bool) -> bool:
    """FR #12281: a non-chair overlay must not Stop/Start the local chair."""
    return not overlay


def _try_load_clf():
    found = ensure_script_dir_on_path(
        "chair_log_freshness.py",
        start=Path(__file__).resolve().parent,
    )
    if found is None:
        return None
    import chair_log_freshness as clf  # noqa: WPS433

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


def heal_stall(chair: Path, snap: dict[str, Any]) -> dict[str, Any]:
    """Write fingerprint; prefer shop-wire only when cmd-trace is fresh (FR #14342)."""
    clf = _try_load_clf()
    if clf is None:
        return {"attempted": False, "error": "chair_log_freshness_missing"}
    stamp = clf.write_outbox_pos_stall_fingerprint(chair, snap)
    out: dict[str, Any] = {
        "attempted": True,
        "stamp": str(stamp),
        "fingerprint": snap.get("fingerprint") or clf.OUTBOX_POS_STALL_FINGERPRINT,
        "shop_wire": None,
    }
    try:
        import shop_wire_assign as swa  # type: ignore

        out["shop_wire"] = {
            "available": True,
            "note": "do not treat write-only as feed; need pos advance or cmd-trace",
            "cmd_trace_mute": swa.cmd_trace_mute_snapshot(chair),
        }
    except Exception as e:
        out["shop_wire"] = {"available": False, "error": type(e).__name__}
    return out


def check(args):
    chair, digest = resolve_homes(args)
    findings: list[str] = []
    notes: list[str] = []
    svc = _service_state("ircJeeves")
    listen = _port_listening(BOBCALLBACK_PORT)
    chair_up = svc.lower() == "running" or listen

    clf = _try_load_clf()
    if clf is None:
        if not chair_up:
            notes.append(
                f"soft-ok chair not local (ircJeeves={svc} listen:{BOBCALLBACK_PORT}={listen}); FR #8579"
            )
            notes.append(CHAIR_LOG_FRESHNESS_MISSING)
            overlay = non_chair_overlay(chair, digest, require_missing_queue=False)
            payload = {
                "ok": True,
                "skipped": "chair_not_local",
                "services": {"ircJeeves": svc},
                "stalled": False,
                "stall": None,
                "findings": [],
                "notes": notes,
                "marker": "fr14342_outbox_pos_stall",
                "require_machine_live": "walrus",
            }
            if overlay:
                payload.update(overlay)
            return payload, EXIT_OK
        raise FileNotFoundError(CHAIR_LOG_FRESHNESS_MISSING)

    snap = clf.outbox_pos_stall_snapshot(chair)

    if not chair_up:
        notes.append(
            f"soft-ok chair not local (ircJeeves={svc} listen:{BOBCALLBACK_PORT}={listen}); FR #8579"
        )
        overlay = non_chair_overlay(chair, digest, require_missing_queue=False)
        payload = {
            "ok": True,
            "skipped": "chair_not_local",
            "services": {"ircJeeves": svc},
            "stalled": False,
            "stall": snap,
            "findings": [],
            "notes": notes,
            "marker": "fr14342_outbox_pos_stall",
            "require_machine_live": "walrus",
        }
        if overlay:
            payload.update(overlay)
        return payload, EXIT_OK

    heal = None
    overlay = non_chair_overlay(chair, digest, require_missing_queue=False)
    do_heal = not bool(getattr(args, "no_heal", False))
    if snap.get("stalled"):
        findings.append(
            "FR #14342 outbox_pos_stall: chair outbox.txt grows but outbox.txt.pos "
            f"frozen pending_bytes={snap.get('pending_bytes')} "
            f"pos_stale_s={snap.get('pos_stale_s')} threshold_s={snap.get('threshold_s')}; "
            "heal=watch_outbox_stall_or_ircJeeves_restart "
            "(shop-wire alone does not feed without .pos advance)"
        )
        if do_heal:
            try:
                heal = heal_stall(chair, snap)
                notes.append(f"heal stamp={heal.get('stamp')}")
            except Exception as e:
                heal = {"attempted": True, "error": f"{type(e).__name__}:{e}"}
                notes.append(f"heal error: {heal['error']}")

    ok = not findings
    return (
        {
            "ok": ok,
            "services": {"ircJeeves": svc},
            "stalled": bool(snap.get("stalled")),
            "stall": snap,
            "heal": heal,
            "findings": findings,
            "notes": notes,
            "marker": "fr14342_outbox_pos_stall",
            "require_machine_live": "walrus",
        },
        EXIT_OK if ok else EXIT_FINDING,
    )


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    no_heal = False
    filtered = []
    for a in argv:
        if a == "--no-heal":
            no_heal = True
        else:
            filtered.append(a)

    def _check(args):
        args.no_heal = no_heal
        return check(args)

    return run_check(
        "outbox_pos_stall",
        "chair outbox.txt.pos stall while ircJeeves Running (FR #14342; exit 0/1/2)",
        _check,
        filtered,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())