"""Seat preflight: can this Windows principal use ``C:\\passwords``?

FR #10881: priority-mcp live prepare proofs and other CredMan-backed jobs read
fleet secrets from ``C:\\passwords``. Cloud seats and ``ircBob`` often run as
``NT AUTHORITY\\SYSTEM``; a host-local ACL that only grants Administrators blocks
those jobs with Access denied before any harness runs.

This probe never reads secret file bodies and never logs filenames.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any

DEFAULT_PASSWORDS_DIR = Path(r"C:\passwords")


def seat_principal() -> str:
    domain = (os.environ.get("USERDOMAIN") or "").strip()
    user = (os.environ.get("USERNAME") or "").strip()
    if domain and user:
        return f"{domain}\\{user}"
    return getpass.getuser()


def probe_passwords_dir(
    passwords_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Return a JSON-safe report for operator preflight (no secret contents)."""
    path = Path(passwords_dir) if passwords_dir is not None else DEFAULT_PASSWORDS_DIR
    principal = seat_principal()
    out: dict[str, Any] = {
        "fr": "FR #10881",
        "path": str(path),
        "principal": principal,
        "exists": False,
        "list_ok": False,
        "readable": False,
        "entry_count": 0,
        "error": None,
        "remediation": (
            "Grant the seat principal (SYSTEM / ircBob service account / cloud agent) "
            "Read (& List) on C:\\passwords, or run live priority prepare proofs under an "
            "interactive profile that already has CredMan + C:\\passwords (see "
            "priority-mcp v2/tests/live-prepare-proof-fr848/README.md)."
        ),
    }
    try:
        present = path.exists()
    except OSError:
        out["error"] = "access_denied"
        out["ok"] = False
        return out
    if not present:
        out["error"] = "missing"
        out["ok"] = False
        return out
    out["exists"] = True
    out["readable"] = os.access(path, os.R_OK)
    try:
        names = os.listdir(path)
        out["list_ok"] = True
        out["entry_count"] = len(names)
    except PermissionError:
        out["error"] = "access_denied"
    except OSError as exc:
        out["error"] = type(exc).__name__.lower()
    if out["list_ok"] and out["readable"]:
        out["ok"] = True
    else:
        out["ok"] = False
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--dir",
        dest="passwords_dir",
        default=str(DEFAULT_PASSWORDS_DIR),
        help="Passwords directory to probe (default C:\\passwords)",
    )
    p.add_argument("--json", action="store_true", help="Print JSON only")
    args = p.parse_args(argv)
    report = probe_passwords_dir(args.passwords_dir)
    text = json.dumps(report, indent=2 if not args.json else None, sort_keys=True)
    if args.json or not sys.stdout.isatty():
        print(text)
    else:
        print(text)
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())