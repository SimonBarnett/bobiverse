"""Shared outbox.txt append helpers (FR #13759)."""
from __future__ import annotations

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