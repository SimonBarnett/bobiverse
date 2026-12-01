#!/usr/bin/env python3
"""Refuse harvest union-merge paths that newly duplicate harvest-tip anchors (FR #11278).

Scans paths listed in ``harvest_lesson_tip.UNION_MERGE_HARVEST_SKILL_PATHS`` that
changed vs ``--base-ref`` (default ``origin/main``). Exit 0 when clean; exit 1 when
a tip merge would stack a second copy of an anchor already on the base.

Used by CI and as a pre-merge gate alongside ``check_conflict_markers.py``.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import harvest_lesson_tip
import intake

DEFAULT_BASE_REF = "origin/main"


def _norm_path(path: str) -> str:
    return str(path or "").strip().replace("\\", "/").lstrip("/")


def changed_union_skill_paths(root: Path, base_ref: str) -> list[str]:
    """Union-merge skill paths that differ between HEAD and base_ref."""
    proc = subprocess.run(
        ["git", "diff", "--name-only", f"{base_ref}...HEAD"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git diff --name-only {base_ref}...HEAD failed: {proc.stderr or proc.stdout}"
        )
    union = harvest_lesson_tip.UNION_MERGE_HARVEST_SKILL_PATHS
    out: list[str] = []
    for line in (proc.stdout or "").splitlines():
        p = _norm_path(line)
        if p in union:
            out.append(p)
    return sorted(out)


def read_file_at_ref(root: Path, path: str, ref: str) -> str:
    proc = subprocess.run(
        ["git", "show", f"{ref}:{path}"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return ""
    return proc.stdout or ""


def check_path(root: Path, path: str, base_ref: str) -> list[str]:
    head = (root / path).read_text(encoding="utf-8-sig")
    base = read_file_at_ref(root, path, base_ref)
    return intake.harvest_tip_anchors_newly_duplicated(base, head)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root (default: cwd)",
    )
    parser.add_argument(
        "--base-ref",
        default=DEFAULT_BASE_REF,
        help=f"Git ref for base side of diff (default: {DEFAULT_BASE_REF})",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Optional explicit paths; default scans git-changed union paths",
    )
    ns = parser.parse_args(args)
    root = ns.root.resolve()
    paths = [_norm_path(p) for p in ns.paths if _norm_path(p)]
    if not paths:
        try:
            paths = changed_union_skill_paths(root, ns.base_ref)
        except RuntimeError as e:
            sys.stderr.write(str(e) + "\n")
            return 1
    if not paths:
        return 0
    failed = False
    for path in paths:
        try:
            dupes = check_path(root, path, ns.base_ref)
        except OSError as e:
            sys.stderr.write(f"{path}: read error: {e}\n")
            failed = True
            continue
        if dupes:
            failed = True
            sys.stderr.write(
                f"{path}: newly duplicated harvest-tip anchor(s): {', '.join(dupes)}\n"
            )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())