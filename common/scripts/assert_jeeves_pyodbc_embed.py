#!/usr/bin/env python3
"""Assert a built jeeves PyInstaller tree embeds pyodbc.

Scans PYZ-00.pyz and, when pyodbc is not in the PYZ TOC, one-file *.exe
CArchiveReader TOCs under the work dir (webhooks.exe layout). Exit 0 when
pyodbc is present, 1 when it is missing.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def find_pyz(root: Path) -> Path | None:
    hits = sorted(root.rglob("PYZ-00.pyz"))
    return hits[0] if hits else None


def _names(raw) -> set[str]:
    if isinstance(raw, dict):
        return {str(k) for k in raw.keys()}
    return {str(x) for x in raw}


def toc_names(pyz: Path) -> set[str]:
    try:
        from PyInstaller.loader.pyimod01_archive import ZlibArchiveReader
    except Exception:
        from PyInstaller.archive.readers import ZlibArchiveReader  # type: ignore
    arch = ZlibArchiveReader(str(pyz))
    raw = getattr(arch, "toc", None) or getattr(arch, "_toc", None) or {}
    return _names(raw)


def exe_names(exe: Path) -> set[str]:
    """C-extension modules live in the EXE archive, not the PYZ."""
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except Exception:
        return set()
    try:
        arch = CArchiveReader(str(exe))
    except Exception:
        return set()
    return _names(getattr(arch, "toc", None) or {})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path, help="PyInstaller work/dist parent dir")
    args = p.parse_args(argv)
    pyz = find_pyz(args.work)
    if pyz is None:
        print("no PYZ-00.pyz under", args.work)
        return 1
    names = toc_names(pyz)
    present = any(x == "pyodbc" or x.startswith("pyodbc") for x in names)
    if not present:
        for exe in sorted(args.work.rglob("*.exe")):
            if any(x == "pyodbc" or x.startswith("pyodbc") for x in exe_names(exe)):
                print(f"pyodbc present in {exe}")
                return 0
        print("PYZ missing pyodbc")
        return 1
    print(f"pyodbc present in {pyz}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
