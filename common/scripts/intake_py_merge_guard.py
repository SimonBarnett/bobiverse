#!/usr/bin/env python3
"""Refuse intake.py tips that drop merge-base imports (FR #13946).

When ``common/scripts/intake.py`` changes, compare module-level imports on
``HEAD`` against the merge-base with the default branch. Missing imports that
were present on the base (main-only symbols) indicate a stale full-file
replace and must fail CI / pre-push.
"""
from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from pathlib import Path

INTAKE_REL = Path("common/scripts/intake.py")


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def merge_base_sha(repo: Path, base_ref: str) -> str | None:
    proc = _run_git(repo, "merge-base", "HEAD", base_ref)
    if proc.returncode != 0:
        return None
    sha = (proc.stdout or "").strip()
    return sha or None


def file_changed_since_base(repo: Path, base_sha: str, rel: Path) -> bool:
    proc = _run_git(repo, "diff", "--name-only", base_sha, "HEAD", "--", str(rel))
    if proc.returncode != 0:
        return True
    names = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    return any(n.replace("\\", "/") == str(rel).replace("\\", "/") for n in names)


def git_show_text(repo: Path, rev: str, rel: Path) -> str | None:
    proc = _run_git(repo, "show", f"{rev}:{rel.as_posix()}")
    if proc.returncode != 0:
        return None
    return proc.stdout


def module_import_lines(source: str) -> set[str]:
    """Stable import surface tokens for top-level import / from-import lines."""
    tree = ast.parse(source)
    out: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name
                out.add(f"import {alias.name!s} as {name!s}" if alias.asname else f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                name = alias.asname or alias.name
                if mod:
                    out.add(
                        f"from {mod} import {alias.name!s} as {name!s}"
                        if alias.asname
                        else f"from {mod} import {alias.name}"
                    )
                else:
                    out.add(f"from . import {alias.name}")
    return out


def dropped_imports(base_src: str, tip_src: str) -> list[str]:
    base = module_import_lines(base_src)
    tip = module_import_lines(tip_src)
    return sorted(base - tip)


def check_repo(repo: Path, base_ref: str, intake_rel: Path = INTAKE_REL) -> tuple[int, list[str]]:
    repo = repo.resolve()
    tip_path = repo / intake_rel
    if not tip_path.is_file():
        return 2, [f"missing tip file {intake_rel.as_posix()}"]

    base_sha = merge_base_sha(repo, base_ref)
    if not base_sha:
        return 2, [f"merge-base HEAD..{base_ref} failed"]

    if not file_changed_since_base(repo, base_sha, intake_rel):
        return 0, []

    base_src = git_show_text(repo, base_sha, intake_rel)
    if base_src is None:
        # New file on tip; nothing to drop from main.
        return 0, []

    try:
        tip_src = tip_path.read_text(encoding="utf-8")
    except OSError as exc:
        return 2, [f"read tip: {exc}"]

    missing = dropped_imports(base_src, tip_src)
    if missing:
        return 1, missing
    return 0, []


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="FR #13946 intake.py merge-base import guard")
    p.add_argument("--root", type=Path, default=Path("."), help="git repo root")
    p.add_argument(
        "--base",
        default="origin/main",
        help="branch/ref for merge-base (default origin/main)",
    )
    args = p.parse_args(argv)

    code, missing = check_repo(args.root, args.base)
    if code == 0:
        print("INTAKE_PY_MERGE_OK")
        return 0
    if code == 2:
        for msg in missing:
            print(f"INTAKE_PY_MERGE_ERROR {msg}", file=sys.stderr)
        return 2
    print("INTAKE_PY_MERGE_REFUSE dropped_imports=", len(missing), file=sys.stderr)
    for line in missing[:40]:
        print(f"  - {line}", file=sys.stderr)
    if len(missing) > 40:
        print(f"  ... and {len(missing) - 40} more", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())