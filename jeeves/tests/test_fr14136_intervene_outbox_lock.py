"""FR #14136: intervene_assign outbox append lock + retry + batch rollback."""
from __future__ import annotations

import errno
import sys
from pathlib import Path
from unittest.mock import patch

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import intervene_assign as ia  # noqa: E402


def _stub_dedupe(module):
    def filter_assign_lines_for_append(_outbox, lines, queue_home=None):
        return list(lines), []

    module.filter_assign_lines_for_append = filter_assign_lines_for_append
    return module


def test_fr14136_permission_denied_rolls_back_partial_batch(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.txt"
    outbox.write_bytes(b"prefix\n")
    module = type("M", (), {})()
    monkeypatch.setattr(ia, "_assign_dedupe_module", lambda: _stub_dedupe(module))

    calls = {"n": 0}
    real_open = ia.Path.open

    def open_wrapper(self, mode="r", *args, **kwargs):
        if self == outbox and "b" in mode and "a" in mode:
            calls["n"] += 1
            if calls["n"] == 2:
                raise PermissionError(errno.EACCES, "Permission denied")
        return real_open(self, mode, *args, **kwargs)

    with patch.object(ia.Path, "open", open_wrapper):
        written, skipped = ia.append_outbox_lines(
            outbox,
            ["PRIVMSG #bobiverse :!assign a b FR 1", "PRIVMSG #bobiverse :!assign c d FR 2"],
            pace_s=0,
            retries=1,
            append_delay_s=0,
            lock_timeout_s=0.1,
        )

    assert written == []
    assert skipped == []
    assert outbox.read_bytes() == b"prefix\n"


def test_fr14136_locked_append_retries_permission_denied(tmp_path):
    outbox = tmp_path / "outbox.txt"
    attempts = {"n": 0}
    real_open = Path.open

    def open_wrapper(self, mode="r", *args, **kwargs):
        if self == outbox and "a" in mode and "b" in mode:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise PermissionError(errno.EACCES, "Permission denied")
        return real_open(self, mode, *args, **kwargs)

    with patch.object(Path, "open", open_wrapper):
        ia._append_outbox_bytes_locked(
            outbox,
            b"PRIVMSG #bobiverse :!assign x y FR 9\n",
            retries=3,
            delay_s=0,
            lock_timeout_s=0.2,
        )

    assert attempts["n"] >= 2
    assert b"!assign x y FR 9" in outbox.read_bytes()