#!/usr/bin/env python3
"""FR #12209: monitor fingerprint when grok-pager agent-host h2 stream failures churn.

Reads the local Grok ``unified.jsonl`` usage log (never auth paths). EXIT 1 with
fingerprint ``grok-pager:agent-host-h2-churn:<machine>`` when h2/stream errors and
multiple ``agent-host daemon started`` lines appear inside the lookback window.

Fixture: ``JEEVES_GROK_PAGER_H2_CHURN_FIXTURE`` path to a unified.jsonl file.
Env: ``BOB_GROK_PAGER_H2_WINDOW_S`` (default 600), ``BOB_GROK_PAGER_H2_MIN_DAEMON_STARTS`` (default 3).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from _common import EXIT_ERROR, EXIT_FINDING, EXIT_OK, run_check

REMEDIATION = (
    "Operator: restart Grok agent-host cleanly; avoid stacking grok-pager sessions; "
    "free RAM; prefer Cursor cloud seats when xAI weekly fuel is low (FR #12209)."
)


def _local_machine_id() -> str:
    raw = (
        os.environ.get("DIGEST_ID")
        or os.environ.get("BOB_MACHINE_ID")
        or os.environ.get("COMPUTERNAME")
        or ""
    ).strip()
    if not raw:
        return "unknown"
    try:
        import bobreport

        return bobreport.fold_machine_id(raw) or raw.lower()
    except Exception:
        return raw.lower()


def _unified_log_path() -> Path | None:
    fixture = (os.environ.get("JEEVES_GROK_PAGER_H2_CHURN_FIXTURE") or "").strip()
    if fixture:
        p = Path(fixture)
        return p if p.is_file() else None
    try:
        import bobreport

        path, _role = bobreport.xai_weekly_log_candidate()
        if path and Path(path).is_file():
            return Path(path)
    except Exception:
        pass
    profile = (os.environ.get("USERPROFILE") or "").strip()
    if profile:
        p = Path(profile) / ".grok" / "logs" / "unified.jsonl"
        if p.is_file():
            return p
    return None


def _window_s() -> int:
    raw = (os.environ.get("BOB_GROK_PAGER_H2_WINDOW_S") or "600").strip()
    try:
        return max(60, int(raw))
    except ValueError:
        return 600


def _min_daemon_starts() -> int:
    raw = (os.environ.get("BOB_GROK_PAGER_H2_MIN_DAEMON_STARTS") or "3").strip()
    try:
        return max(2, int(raw))
    except ValueError:
        return 3


def check(args) -> tuple[dict[str, Any], int]:
    if args.dry_run:
        return (
            {
                "ok": True,
                "check": "grok_pager_h2_churn",
                "dry_run": True,
                "machine": _local_machine_id(),
            },
            EXIT_OK,
        )

    log_path = _unified_log_path()
    if log_path is None:
        return (
            {
                "ok": True,
                "check": "grok_pager_h2_churn",
                "machine": _local_machine_id(),
                "notes": ["no local unified.jsonl"],
            },
            EXIT_OK,
        )

    common_scripts = Path(__file__).resolve().parents[3] / "common" / "scripts"
    if common_scripts.is_dir() and str(common_scripts) not in sys.path:
        sys.path.insert(0, str(common_scripts))
    import grok_pager_restart as gpr  # noqa: WPS433

    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return (
            {
                "ok": False,
                "check": "grok_pager_h2_churn",
                "error": str(exc),
                "log_path": str(log_path),
            },
            EXIT_ERROR,
        )

    tail = lines[-4000:] if len(lines) > 4000 else lines
    churn = gpr.detect_grok_pager_h2_churn(
        tail,
        window_s=_window_s(),
        min_daemon_starts=_min_daemon_starts(),
    )
    machine = _local_machine_id()
    if churn is None:
        return (
            {
                "ok": True,
                "check": "grok_pager_h2_churn",
                "machine": machine,
                "log_path": str(log_path),
            },
            EXIT_OK,
        )

    fp = gpr.fingerprint_for(machine)
    finding = (
        f"grok_pager_h2_churn machine={machine} daemon_starts={churn['daemon_starts']} "
        f"h2_hits={churn['h2_hits']} window_s={churn['window_s']} fingerprint={fp}"
    )
    return (
        {
            "ok": False,
            "check": "grok_pager_h2_churn",
            "machine": machine,
            "fingerprint": fp,
            "fingerprints": [fp],
            "churn": churn,
            "log_path": str(log_path),
            "findings": [finding],
            "remediation": REMEDIATION,
        },
        EXIT_FINDING,
    )


def main(argv=None) -> int:
    return run_check(
        "grok_pager_h2_churn",
        "Grok pager agent-host h2 stream restart churn (exit 0/1/2)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())