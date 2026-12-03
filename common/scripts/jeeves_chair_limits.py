"""Chair process limits.

The ircJeeves process does not write the fleet snapshot, does not read token
pools, and does not call GitHub. Shop work is GET /gitlocal/work.
"""
from __future__ import annotations

import sys
from pathlib import Path


def running_as_jeeves_chair() -> bool:
    """True when this process is the chair executable, not pytest or the ear."""
    parts = [sys.executable]
    if sys.argv:
        parts.append(sys.argv[0])
    blob = " ".join(parts).lower().replace("\\", "/")
    name = Path(sys.argv[0]).name.lower() if sys.argv else ""
    if name in ("jeeves.exe", "jeeves-webhooks.exe"):
        return True
    return "/jeeves.exe" in blob or blob.endswith("jeeves.exe") or "jeeves-webhooks.exe" in blob
