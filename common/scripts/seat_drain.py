"""FR #11070: graceful agent-seat drain markers (no taskkill, no !recycleseat)."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

_CLOUD_TAIL_RE = re.compile(r"-(cloud|cursor)(\d+)$", re.I)
_NICK_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def queue_dir(install_root: Path | str) -> Path:
    return Path(install_root).joinpath("run", "seats-drain")


def marker_path(install_root: Path | str, nick: str) -> Path:
    safe = _NICK_SAFE_RE.sub("_", (nick or "").strip()) or "unknown"
    return queue_dir(install_root) / f"{safe}.json"


def queue_drain(
    install_root: Path | str,
    nicks: list[str],
    *,
    by: str = "",
    now: float | None = None,
) -> list[str]:
    """Write one drain marker per nick; returns nicks actually queued."""
    root = Path(install_root)
    d = queue_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    ts = float(time.time() if now is None else now)
    out: list[str] = []
    for nick in nicks:
        n = (nick or "").strip()
        if not n:
            continue
        body = {"v": 1, "nick": n, "by": str(by or ""), "ts": ts}
        path = marker_path(root, n)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(body) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        out.append(n)
    return out


def is_drain_requested(install_root: Path | str, nick: str) -> bool:
    return marker_path(install_root, nick).is_file()


def read_drain_marker(install_root: Path | str, nick: str) -> dict | None:
    path = marker_path(install_root, nick)
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        return doc if isinstance(doc, dict) else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"nick": nick}


def clear_drain(install_root: Path | str, nick: str) -> None:
    try:
        marker_path(install_root, nick).unlink()
    except OSError:
        pass


def cloud_drain_sort_key(nick: str, machine: str) -> tuple[int, int, str]:
    """Highest ``-cloudXX`` suffix first; other agent nicks after cloud seats."""
    n = (nick or "").strip().lower()
    mid = (machine or "").strip().lower()
    m = _CLOUD_TAIL_RE.search(n)
    if m and (not mid or n.startswith(mid + "-")):
        kind = m.group(1)
        # Leftover -cloudN leaves before -cursorN at the same index.
        rank = 0 if kind == "cloud" else 1
        return (0, -int(m.group(2)), rank, n)
    return (1, 0, 0, n)


def pick_drain_victims(live_nicks: list[str], target: int, machine: str) -> list[str]:
    """Select which live seats to drain when ``len(live) > target``."""
    tgt = max(0, int(target))
    ordered = sorted({(n or "").strip() for n in live_nicks if (n or "").strip()}, key=lambda n: cloud_drain_sort_key(n, machine))
    excess = len(ordered) - tgt
    if excess <= 0:
        return []
    return ordered[:excess]