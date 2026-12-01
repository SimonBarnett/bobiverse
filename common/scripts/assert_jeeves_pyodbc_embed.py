#!/usr/bin/env python3
"""Assert a built jeeves PyInstaller tree embeds pyodbc.

Looks for PYZ-00.pyz under the build work dir. Exit 0 when pyodbc is in the
archive TOC, 1 when it is missing.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def find_pyz(root: Path) -> Path | None:
    hits = sorted(root.rglob("PYZ-00.pyz"))
    return hits[0] if hits else None


def toc_names(pyz: Path) -> set[str]:
    try:
        from PyInstaller.loader.pyimod01_archive import ZlibArchiveReader
    except Exception:
        from PyInstaller.archive.readers import ZlibArchiveReader  # type: ignore
    arch = ZlibArchiveReader(str(pyz))
    raw = getattr(arch, "toc", None) or getattr(arch, "_toc", None) or {}
    if isinstance(raw, dict):
        return {str(k) for k in raw.keys()}
    return {str(x) for x in raw}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path, help="PyInstaller work/dist parent dir")
    args = p.parse_args(argv)
    pyz = find_pyz(args.work)
    if pyz is None:
        print("no PYZ-00.pyz under", args.work)
        return 1
    names = toc_names(pyz)
    present = any(x == "pyodbc" or x.startswith("pyodbc.") for x in names)
    if not present:
        print("PYZ missing pyodbc")
        return 1
    print(f"pyodbc present in {pyz}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
