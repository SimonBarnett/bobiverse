"""Shared outbox.txt append helpers (FR #13759 / #14135)."""
from __future__ import annotations

import contextlib
import errno
import os
import time
from pathlib import Path


def outbox_needs_leading_newline(path: Path) -> bool:
    """True when appending would glue onto a partial line (no trailing LF/CR)."""
    if not path.is_file():
        return False
    try:
        raw = path.read_bytes()
    except OSError:
        return False
    return bool(raw) and not raw.endswith((b"\n", b"\r"))


def outbox_leading_newline_prefix(path: Path) -> str:
    return "\n" if outbox_needs_leading_newline(path) else ""


def _retryable_outbox_oserror(exc: OSError) -> bool:
    code = getattr(exc, "errno", None)
    if code in (errno.EACCES, errno.EPERM, errno.EAGAIN, errno.EBUSY, 13):
        return True
    winerror = getattr(exc, "winerror", None)
    return winerror in (5, 32, 33)


@contextlib.contextmanager
def outbox_batch_lock(outbox: Path, *, timeout_s: float = 30.0):
    """Exclusive append lock so intervene does not interleave or leave partial batches."""
    lock_path = outbox.parent / f"{outbox.name}.append.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(0.05, float(timeout_s))
    fh = None
    while True:
        try:
            fh = open(lock_path, "a+b")
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if fh is not None:
                with contextlib.suppress(OSError):
                    fh.close()
                fh = None
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
    try:
        yield
    finally:
        if fh is not None:
            with contextlib.suppress(OSError):
                if os.name == "nt":
                    import msvcrt

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            with contextlib.suppress(OSError):
                fh.close()


def _append_bytes_share_safe(path: Path, payload: bytes) -> None:
    if os.name == "nt":
        _append_bytes_windows(path, payload)
    else:
        with open(path, "ab") as fh:
            fh.write(payload)
            fh.flush()


def _append_bytes_windows(path: Path, payload: bytes) -> None:
    """Match Add-BobiverseOutboxLine.ps1: append with FileShare.ReadWrite."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CreateFileW = kernel32.CreateFileW
    WriteFile = kernel32.WriteFile
    CloseHandle = kernel32.CloseHandle
    SetFilePointer = kernel32.SetFilePointer

    CreateFileW.restype = wintypes.HANDLE
    CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    WriteFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPCVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    WriteFile.restype = wintypes.BOOL
    CloseHandle.argtypes = [wintypes.HANDLE]
    SetFilePointer.argtypes = [
        wintypes.HANDLE,
        wintypes.LONG,
        ctypes.POINTER(wintypes.LONG),
        wintypes.DWORD,
    ]
    SetFilePointer.restype = wintypes.DWORD

    INVALID = wintypes.HANDLE(-1).value
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_ALWAYS = 4
    FILE_ATTRIBUTE_NORMAL = 0x00000080
    FILE_END = 2

    if not path.parent.is_dir():
        path.parent.mkdir(parents=True, exist_ok=True)
    wide = str(path)
    handle = CreateFileW(
        wide,
        GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_ALWAYS,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == INVALID:
        raise OSError(ctypes.get_last_error(), "CreateFileW failed", wide)
    try:
        SetFilePointer(handle, 0, None, FILE_END)
        n = len(payload)
        written = wintypes.DWORD(0)
        ok = WriteFile(handle, payload, n, ctypes.byref(written), None)
        if not ok or int(written.value) != n:
            raise OSError(ctypes.get_last_error(), "WriteFile failed", wide)
    finally:
        CloseHandle(handle)


def append_outbox_payload(
    path: Path,
    payload: bytes,
    *,
    retries: int = 12,
    delay_s: float = 0.05,
    lock_timeout_s: float = 30.0,
    apply_leading_newline: bool = True,
) -> None:
    """Append one UTF-8 payload under an exclusive lock; retry Errno 13 (FR #14135)."""
    if not payload:
        return
    p = Path(path)
    if apply_leading_newline:
        prefix = outbox_leading_newline_prefix(p).encode("utf-8")
        if prefix:
            payload = prefix + payload
    p.parent.mkdir(parents=True, exist_ok=True)
    last_err: OSError | None = None
    attempts = max(1, int(retries))
    for i in range(attempts):
        try:
            with outbox_batch_lock(p, timeout_s=lock_timeout_s):
                _append_bytes_share_safe(p, payload)
            return
        except OSError as e:
            last_err = e
            if not _retryable_outbox_oserror(e) or i + 1 >= attempts:
                break
            time.sleep(delay_s * (i + 1))
    if last_err is not None:
        raise last_err
    raise OSError(errno.EIO, "append_outbox_payload failed")