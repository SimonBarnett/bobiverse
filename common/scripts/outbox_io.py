"""Shared outbox.txt append helpers (FR #13759 / #14135 / #14578 / #14677 / #14712 / #14794 / #14913)."""
from __future__ import annotations

import contextlib
import errno
import os
import re
import time
from pathlib import Path

_ACK_RX = re.compile(r"(?i)^ACK\b")
_DONE_RX = re.compile(r"(?i)^DONE\b")
_FREE_RX = re.compile(r"(?i)^(NACK|GIVEUP)\b")
_JOB_VERB_RX = re.compile(r"(?i)\b(ACK|DONE|NACK|GIVEUP)\b")
_PRIVMSG_RX = re.compile(r"(?is)^PRIVMSG\s+\S+\s+:(.*)$")
_BARE_REASON_RX = re.compile(
    r"(?i)^(reason=|require_machine=|duplicate of #|busy, holding )"
)
_THINKING_PREFIX_RX = re.compile(r"(?i)^thinking\b")
_THINKING_GLUED_RX = re.compile(r"(?i)(?<=[a-z0-9.])thinking\b")


def _agent_thinking_pollution(payload: str) -> bool:
    """Model reasoning must never ship on the shop outbox wire (FR #14794)."""
    text = (payload or "").strip()
    if not text:
        return False
    if _THINKING_PREFIX_RX.match(text):
        return True
    return bool(_THINKING_GLUED_RX.search(text))


def outbox_extract_payload(line: str) -> str:
    """Chat payload from a drain line (strip optional ``PRIVMSG <target> :``)."""
    t = (line or "").strip()
    m = _PRIVMSG_RX.match(t)
    return (m.group(1) if m else t).strip()


def _bare_shop_wire_allowed(payload: str) -> bool:
    """True for program/agent bare lines that are valid shop wire (not prose). FR #14677."""
    if _ACK_RX.match(payload) or _DONE_RX.match(payload) or _FREE_RX.match(payload):
        return True
    if _BARE_REASON_RX.match(payload):
        return True
    return False


def outbox_program_append_refuse_reason(text: str) -> str | None:
    """Why the ear program must refuse a seat outbox append (FR #14913).

    Narrower than outbox_append_refuse_reason: program paths may still write
    ``cloud:`` monitoring payloads that drain refuses for IRC; agent thinking must
    never be appended by the program.
    """
    raw = "" if text is None else str(text)
    if not raw.strip():
        return "empty"
    if "\n" in raw or "\r" in raw:
        return "multiline"
    payload = outbox_extract_payload(raw.strip())
    if _agent_thinking_pollution(payload):
        return "agent-thinking"
    return None


def outbox_append_refuse_reason(text: str) -> str | None:
    """Why an append must not be written (multiline / polluted wire). FR #14578 / #14677."""
    raw = "" if text is None else str(text)
    if not raw.strip():
        return "empty"
    if "\n" in raw or "\r" in raw:
        return "multiline"
    return outbox_send_refuse_reason(raw.strip())


def outbox_send_refuse_reason(line: str) -> str | None:
    """Why a drained outbox line must not hit IRC (polluted wire). FR #14578 / #14677 / #14794."""
    ln = (line or "").strip()
    if not ln:
        return "empty"
    payload = outbox_extract_payload(ln)
    is_privmsg = re.match(r"(?i)^PRIVMSG\s+\S+\s*:", ln) is not None
    if any(ord(c) < 32 and c not in "\t" for c in payload):
        return "control-char"
    job_at_start = bool(
        _ACK_RX.match(payload) or _DONE_RX.match(payload) or _FREE_RX.match(payload)
    )
    if job_at_start and _agent_thinking_pollution(payload):
        return "agent-thinking"
    if is_privmsg:
        if job_at_start or _BARE_REASON_RX.match(payload):
            return None
        if _JOB_VERB_RX.search(payload):
            return "embedded job-wire"
        if _agent_thinking_pollution(payload):
            return "agent-thinking"
        return "non-wire privmsg"
    if _agent_thinking_pollution(payload):
        return "agent-thinking"
    if _bare_shop_wire_allowed(payload):
        return None
    if len(payload) > 400:
        return "overlong bare line"
    return "non-wire bare line"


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


def compact_outbox_wire_lines(
    path: Path,
    *,
    max_bytes: int = 65_536,
) -> dict[str, int | bool]:
    """Drop refused lines; rotate the file when polluted or over ``max_bytes`` (FR #14712).

    Cloud agents sometimes append bare thinking/prose directly to ``outbox.txt``.
    Relay refuses those lines, but the file still grows without compaction.
    """
    p = Path(path)
    if not p.is_file():
        return {"rotated": False, "kept": 0, "dropped": 0, "before_bytes": 0}
    try:
        raw = p.read_bytes()
    except OSError:
        return {"rotated": False, "kept": 0, "dropped": 0, "before_bytes": 0}
    before = len(raw)
    if before <= 0:
        return {"rotated": False, "kept": 0, "dropped": 0, "before_bytes": 0}
    text = raw.decode("utf-8-sig", errors="replace")
    kept_lines: list[str] = []
    dropped = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if outbox_send_refuse_reason(line):
            dropped += 1
            continue
        kept_lines.append(line)
    need = dropped > 0 or before > max(4096, int(max_bytes))
    if not need:
        return {"rotated": False, "kept": len(kept_lines), "dropped": dropped, "before_bytes": before}
    stamp = time.strftime("%Y%m%d%H%M%S")
    backup = p.with_name(f"{p.name}.polluted-{stamp}")
    try:
        p.replace(backup)
    except OSError:
        return {"rotated": False, "kept": len(kept_lines), "dropped": dropped, "before_bytes": before}
    body = "\n".join(kept_lines)
    if body:
        body += "\n"
    try:
        p.write_text(body, encoding="utf-8")
    except OSError:
        return {"rotated": False, "kept": 0, "dropped": dropped, "before_bytes": before}
    return {"rotated": True, "kept": len(kept_lines), "dropped": dropped, "before_bytes": before}