"""FR #10601: refuse replacing installed bob-ear.exe under no-update / seats-off guards."""
from __future__ import annotations

import json
import os
from pathlib import Path

from ear_cloud_workers import read_bridge_seat_target


def bob_ear_install_refused(install_root: Path | str) -> str:
    """Non-empty reason when scripts\\bob-ear.exe must not be replaced."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    for scope in ("BOBIVERSE_NO_UPDATE",):
        raw = (os.environ.get(scope) or "").strip()
        if raw == "1":
            return "BOBIVERSE_NO_UPDATE=1"
    for rel in ("home/no-update.guard", "no-update.guard"):
        if (root / rel).is_file():
            return rel.replace("/", "\\") + " present"
    if (root / "run/startworker/empty-online.disabled").is_file():
        return "empty-online.disabled present"
    target = read_bridge_seat_target()
    if target is not None and int(target) == 0:
        return "seat_target=0"
    return ""


def gate_json_line(reason: str) -> str:
    return json.dumps({"refused": bool(reason), "reason": reason or ""}, sort_keys=True)