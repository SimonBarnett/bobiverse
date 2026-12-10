#!/usr/bin/env python3
"""CI / pre-push: refuse merge previews that drop harvest gates on main (FR #14270).

Run from a git checkout with ``origin/main`` fetched. Exit 0 when clean; exit 1
when ``git merge-tree`` preview would remove ``Test-Harvest*`` functions or
``harvest-priority-skills`` routing still present on the base ref.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import merge_preview_main_symbols as mpms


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
        default=mpms.DEFAULT_BASE_REF,
        help=f"Mainline ref (default: {mpms.DEFAULT_BASE_REF})",
    )
    parser.add_argument(
        "--head-ref",
        default="HEAD",
        help="Tip ref to merge (default: HEAD)",
    )
    ns = parser.parse_args(args)
    root = ns.root.resolve()
    try:
        errs = mpms.check_merge_preview(
            root, base_ref=ns.base_ref, head_ref=ns.head_ref
        )
    except RuntimeError as e:
        sys.stderr.write(str(e) + "\n")
        return 1
    if not errs:
        return 0
    for line in errs:
        sys.stderr.write(line + "\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())