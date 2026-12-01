#!/usr/bin/env python3
"""FR #4608 / #10999: assert a built jeeves PyInstaller tree embeds current gitclaim.

Looks for ``PYZ-00.pyz`` under a build work dir (or a direct ``gitclaim*.pyc``),
reads it with PyInstaller's own ``ZlibArchiveReader`` (a PYZ is NOT a zip file,
see the follow-up to #4608), and inspects the frozen ``gitclaim`` *code object*.

FR #10999: ``review_blocked_for_author`` is a no-op (docstring marker + immediate
``return False``). ``nick_inherits_dead_seat`` must not exist in the module.

Exit 0 on pass, 1 on fail, 2 when no archive is present and --allow-missing.
"""

from __future__ import annotations

import argparse
import dis
import marshal
import sys
import types
from pathlib import Path

FUNC = "review_blocked_for_author"
DOC_MARKER = "FR #10999"
REMOVED_FUNC = "nick_inherits_dead_seat"
MODULE = "gitclaim"


def find_pyz(root: Path) -> Path | None:
    hits = sorted(root.rglob("PYZ-00.pyz"))
    return hits[0] if hits else None


def iter_code(co: types.CodeType):
    yield co
    for c in co.co_consts:
        if isinstance(c, types.CodeType):
            yield from iter_code(c)


def find_func(module_code: types.CodeType, name: str = FUNC) -> types.CodeType | None:
    for co in iter_code(module_code):
        if co.co_name == name:
            return co
    return None


def module_defines(module_code: types.CodeType, name: str) -> bool:
    for co in iter_code(module_code):
        if co.co_name == name:
            return True
    return False


def problems_in_module_code(module_code: types.CodeType) -> list[str]:
    """Return a list of reasons the frozen gitclaim is stale ([] = OK)."""
    fn = find_func(module_code)
    if fn is None:
        return [f"function {FUNC} not found"]
    out: list[str] = []
    if module_defines(module_code, REMOVED_FUNC):
        out.append(f"{REMOVED_FUNC} still defined (remove FR #10999)")
    doc = fn.co_consts[0] if fn.co_consts and isinstance(fn.co_consts[0], str) else ""
    if DOC_MARKER not in doc:
        out.append(f"{FUNC} docstring lacks {DOC_MARKER!r}")
    instrs = list(dis.get_instructions(fn))
    if not any(ins.opname in ("RETURN_CONST", "RETURN_VALUE") for ins in instrs):
        out.append(f"{FUNC} has no return")
    false_returns = [
        ins
        for ins in instrs
        if ins.opname == "RETURN_CONST" and ins.argval is False
    ]
    if not false_returns:
        out.append(f"{FUNC} does not return False (stale self-MRB gate?)")
    return out


def _fail(msg: str) -> None:
    raise SystemExit(f"FR #4608: {msg}")


def read_pyz_module(pyz: Path, name: str = MODULE) -> types.CodeType:
    try:
        from PyInstaller.archive.readers import ZlibArchiveReader
    except Exception as exc:  # pragma: no cover - build box always has PyInstaller
        _fail(f"PyInstaller not importable to read {pyz}: {exc}")
    arch = ZlibArchiveReader(str(pyz))
    if name not in arch.toc:
        _fail(f"no {name} module in {pyz} (hidden-import missing?)")
    co = arch.extract(name)
    if isinstance(co, (bytes, bytearray)):
        co = marshal.loads(co)
    if not isinstance(co, types.CodeType):
        _fail(f"{name} in {pyz} is not a code object ({type(co).__name__})")
    return co


def check_module_code(co: types.CodeType, where: str) -> None:
    probs = problems_in_module_code(co)
    if probs:
        _fail(f"embedded gitclaim in {where} stale: " + "; ".join(probs))
    print(f"OK FR #10999: {where} embeds gitclaim without chair self-MRB gates")


def check_pyz(pyz: Path) -> None:
    check_module_code(read_pyz_module(pyz), str(pyz))


def check_pyc_file(path: Path) -> None:
    data = path.read_bytes()
    check_module_code(marshal.loads(data[16:]), str(path))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, help="Build work dir (contains PYZ-00.pyz) or a gitclaim.pyc path")
    p.add_argument("--allow-missing", action="store_true", help="Exit 2 (not 1) when no PYZ/gitclaim is found")
    args = p.parse_args(argv)
    root = args.root
    if not root.exists():
        if args.allow_missing:
            print(f"FR #4608: missing path {root} (allow-missing)", file=sys.stderr)
            return 2
        print(f"FR #4608: path not found: {root}", file=sys.stderr)
        return 1
    if root.is_file():
        check_pyc_file(root)
        return 0
    pyz = find_pyz(root)
    if pyz is None:
        loose = sorted(root.rglob("gitclaim*.pyc"))
        if loose:
            check_pyc_file(loose[0])
            return 0
        msg = f"FR #4608: no PYZ-00.pyz under {root}"
        if args.allow_missing:
            print(msg + " (allow-missing)", file=sys.stderr)
            return 2
        print(msg, file=sys.stderr)
        return 1
    check_pyz(pyz)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())