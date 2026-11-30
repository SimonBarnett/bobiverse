"""FR #10606: operator ear pin enforce — detect drift, restore path, seats-off hygiene."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from hashlib import sha256
from collections.abc import Callable
from pathlib import Path

import ear_cloud_workers as ecw

_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*(.*)\s*$")


def parse_pin_marker_text(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        m = _KEY_RE.match(line)
        if not m:
            continue
        out[m.group(1).strip().lower()] = m.group(2).strip()
    return out


def read_pin_marker(install_root: Path | str) -> dict[str, str] | None:
    root = Path(install_root)
    marker = root / "config" / "ear-pin.marker"
    if not marker.is_file():
        return None
    try:
        return parse_pin_marker_text(marker.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return None


def live_ear_sha256(install_root: Path | str) -> str:
    ear = Path(install_root) / "scripts" / "bob-ear.exe"
    if not ear.is_file():
        return ""
    try:
        return sha256(ear.read_bytes()).hexdigest().upper()
    except OSError:
        return ""


def hash_matches(live: str, spec: dict[str, str]) -> bool:
    live_u = (live or "").strip().upper()
    if not live_u:
        return False
    expected = (spec.get("expected_sha256") or "").strip().upper()
    if expected:
        return live_u == expected or live_u.startswith(expected)
    prefix = (spec.get("sha256_prefix") or "").strip().upper()
    if prefix:
        return live_u.startswith(prefix)
    return False


def _restore_path_candidates(root: Path, raw: str) -> list[Path]:
    """Install-relative restore paths (FR #10663: never double scripts/)."""
    rel = raw.replace("/", "\\").strip().lstrip("\\")
    if not rel:
        return []
    candidates: list[Path] = [root / rel]
    low = rel.lower()
    prefix = "scripts\\"
    if low.startswith(prefix):
        tail = rel[len(prefix) :]
        if tail:
            candidates.append(root / "scripts" / tail)
    else:
        candidates.append(root / "scripts" / rel)
    seen: set[str] = set()
    out: list[Path] = []
    for c in candidates:
        key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def resolve_restore_exe(install_root: Path | str, spec: dict[str, str]) -> Path | None:
    root = Path(install_root)
    raw = (spec.get("restore_source") or spec.get("restore_dir") or "").strip()
    if not raw:
        bak = root / "scripts" / "bob-ear.exe.bak"
        return bak if bak.is_file() else None
    p = Path(raw)
    if not p.is_absolute():
        for candidate in _restore_path_candidates(root, raw):
            if candidate.is_file():
                return candidate
            if candidate.is_dir():
                nested = candidate / "bob-ear.exe"
                if nested.is_file():
                    return nested
        return None
    if p.is_dir():
        candidate = p / "bob-ear.exe"
        return candidate if candidate.is_file() else None
    return p if p.is_file() else None


def upgrade_pause_active(install_root: Path | str) -> bool:
    root = Path(install_root)
    for rel in (
        "config/ear-pin.upgrade-pause",
        "home/ear-pin.upgrade-pause",
    ):
        if (root / rel).is_file():
            return True
    return False


def terminate_stray_agent_cmd() -> int:
    """Kill cursor agent.cmd when seats-off pin enforce runs (ops bridge FR #10606)."""
    if os.name != "nt":
        return 0
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='agent.cmd'\" | "
                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }",
            ],
            capture_output=True,
            text=True,
            timeout=45,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0
    return int(proc.returncode or 0)


def run_seats_off_hygiene(
    install_root: Path | str,
    machine: str,
    log: Callable[[str], None] | None = None,
) -> dict[str, object]:
    write = log or (lambda _: None)
    mid = (machine or "").strip().lower()
    disabled = ecw.disable_cloud_scheduled_tasks(mid, write) if mid else []
    killed = terminate_stray_agent_cmd()
    return {"cloud_tasks_disabled": disabled, "agent_cmd_kill_rc": killed}


def run_check(install_root: Path | str) -> dict[str, object]:
    root = Path(install_root)
    spec = read_pin_marker(root)
    if not spec:
        return {"pin_active": False, "matched": True, "live_sha256": "", "reason": "no marker"}
    if upgrade_pause_active(root):
        return {
            "pin_active": True,
            "matched": True,
            "live_sha256": live_ear_sha256(root),
            "reason": "upgrade-pause",
            "spec": spec,
        }
    live = live_ear_sha256(root)
    matched = hash_matches(live, spec)
    restore = resolve_restore_exe(root, spec)
    return {
        "pin_active": True,
        "matched": matched,
        "live_sha256": live,
        "restore_source": str(restore) if restore else "",
        "spec": spec,
        "reason": "ok" if matched else "drift",
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    install = args[0] if args else os.environ.get("BOB_INSTALL_ROOT") or r"C:\ai\bob"
    if len(args) > 1 and args[1] == "hygiene":
        machine = args[2] if len(args) > 2 else ""
        payload = run_seats_off_hygiene(install, machine)
    else:
        payload = run_check(install)
    sys.stdout.write(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())