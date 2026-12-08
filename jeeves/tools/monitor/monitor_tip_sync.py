# -*- coding: utf-8 -*-
"""FR #14128: compare composed tools/monitor tree to origin/main blob SHAs."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

DEFAULT_BRANCH = "main"
MONITOR_PROBE_FILES = (
    "idle_seats.py",
    "intervene_assign.py",
    "stale_digest.py",
)


def _git(repo: Path, args: list[str], *, timeout: int = 45) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""
    out = (p.stdout or "").strip()
    if not out and p.stderr:
        out = (p.stderr or "").strip()
    return p.returncode, out


def _git_hash_object(path: Path) -> str | None:
    try:
        p = subprocess.run(
            ["git", "hash-object", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (p.stdout or "").strip().lower()
    return out if len(out) == 40 else None


def resolve_bobiverse_git_repo() -> Path | None:
    """Tip checkout used to read origin/main monitor blobs."""
    candidates: list[str] = []
    for key in ("BOBIVERSE_REPO", "BOB_INSTALL_ROOT"):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            candidates.append(raw)
    for fixed in (r"C:\ai\bob", r"D:\ai\bob"):
        if fixed not in candidates:
            candidates.append(fixed)
    for raw in candidates:
        root = Path(raw)
        if (root / ".git").exists():
            return root
        nested = root / "jeeves"
        if (nested / ".git").exists():
            return nested
    return None


def maybe_fetch(repo: Path, branch: str = DEFAULT_BRANCH) -> None:
    if (os.environ.get("BOB_MONITOR_TIP_FRESH_SKIP_FETCH") or "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        return
    if (os.environ.get("BOB_INSTALL_PROVENANCE_SKIP_FETCH") or "").strip().lower() in (
        "1",
        "true",
        "yes",
    ):
        return
    _git(repo, ["fetch", "--quiet", "origin", branch], timeout=120)


def monitor_probe_mismatches(
    install_root: Path,
    repo: Path | None = None,
    *,
    branch: str = DEFAULT_BRANCH,
    fetch: bool = True,
) -> tuple[list[str], str | None]:
    """Return probe filenames that differ from origin/main (empty list = tip-fresh)."""
    if repo is None:
        repo = resolve_bobiverse_git_repo()
    if not repo or not install_root.is_dir():
        return [], "no_repo"
    if fetch:
        maybe_fetch(repo, branch)
    mismatches: list[str] = []
    for name in MONITOR_PROBE_FILES:
        local = install_root / "tools" / "monitor" / name
        if not local.is_file():
            return [name], "missing_local"
        local_h = _git_hash_object(local)
        code, tip_h = _git(
            repo, ["rev-parse", f"origin/{branch}:jeeves/tools/monitor/{name}"]
        )
        if code != 0 or not tip_h:
            return mismatches + [name], "no_tip"
        tip_h = tip_h.strip().lower()
        if not local_h or local_h != tip_h:
            mismatches.append(name)
    return mismatches, None


def monitor_tree_behind(install_root: Path, repo: Path | None = None) -> int | None:
    """1 when any probe mismatches tip; 0 when all match; None when not measurable."""
    mismatches, reason = monitor_probe_mismatches(install_root, repo)
    if reason in ("no_repo", "missing_local", "no_tip"):
        return None
    return 1 if mismatches else 0