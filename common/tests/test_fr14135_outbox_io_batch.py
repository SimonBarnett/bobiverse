"""FR #14135: locked share-safe outbox batch append."""
from __future__ import annotations

import errno
from pathlib import Path

import outbox_io


def test_fr14135_outbox_io_retries_errno_13(tmp_path, monkeypatch):
    path = tmp_path / "outbox.txt"
    calls = {"n": 0}
    real_share = outbox_io._append_bytes_share_safe

    def flaky_share(p, data):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(errno.EACCES, "Permission denied")
        return real_share(p, data)

    monkeypatch.setattr(outbox_io, "_append_bytes_share_safe", flaky_share)
    outbox_io.append_outbox_payload(path, b"line1\n", retries=3, delay_s=0)
    assert path.read_bytes() == b"line1\n"
    assert calls["n"] == 2


def test_fr14135_leading_newline_prefix_on_partial_tail(tmp_path):
    path = tmp_path / "outbox.txt"
    path.write_bytes(b"partial")
    outbox_io.append_outbox_payload(path, b"next\n", delay_s=0)
    assert path.read_bytes() == b"partial\nnext\n"