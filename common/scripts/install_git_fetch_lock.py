"""FR #13697: serialize ``git fetch`` against one fleet install ``.git`` directory.

``ircBob`` service sync and shop seats share the same sparse install checkout.
Concurrent fetch updates ``FETCH_HEAD`` and can fail with Permission denied on
Windows. Named mutex + short wait lets sync and seats take turns.
"""
from __future__ import annotations

import hashlib
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_MUTEX_WAIT_S = 120.0


def _install_root_mutex_key(install_root: str | Path) -> str:
    """Match ``Get-BobiverseGitSafeDirectory`` (FR #7301 / #13697) for mutex hashing."""
    full = str(Path(install_root).resolve())
    if len(full) > 3:
        full = full.rstrip("\\/")
    return full.replace("\\", "/").lower()


def mutex_name_for_install(install_root: str | Path) -> str:
    """Shared name for Python seats and PowerShell Sync (must stay in sync)."""
    digest = hashlib.sha256(_install_root_mutex_key(install_root).encode("utf-8")).hexdigest()[
        :16
    ]
    return f"Global\\bobiverse-install-git-fetch-{digest}"


def git_argv_install_fetch(args: list[str] | tuple[str, ...]) -> tuple[bool, str]:
    """Return (True, install_path) when *args* is ``git -C <install> fetch ...``."""
    tokens = [str(x) for x in args]
    if len(tokens) < 4 or tokens[0] != "git":
        return False, ""
    if "fetch" not in tokens:
        return False, ""
    for index, part in enumerate(tokens):
        if part == "-C" and index + 1 < len(tokens):
            return True, tokens[index + 1]
    return False, ""


@contextmanager
def acquire_install_git_fetch(
    install_root: str | Path,
    *,
    timeout_s: float = DEFAULT_MUTEX_WAIT_S,
) -> Iterator[bool]:
    """Hold the install fetch mutex, or yield False when the wait times out."""
    if sys.platform != "win32":
        yield True
        return
    name = mutex_name_for_install(install_root)
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = (
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    )
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.ReleaseMutex.argtypes = (wintypes.HANDLE,)
    kernel32.ReleaseMutex.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.CreateMutexW(None, False, name)
    if not handle:
        yield True
        return
    wait_ms = max(0, int(float(timeout_s) * 1000))
    try:
        code = kernel32.WaitForSingleObject(handle, wait_ms)
        held = code in (0, 0x00000080)  # WAIT_OBJECT_0, WAIT_ABANDONED
        yield held
    finally:
        try:
            kernel32.ReleaseMutex(handle)
        except Exception:
            pass
        kernel32.CloseHandle(handle)