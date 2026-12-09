"""FR #14136: intervene_assign batch outbox append (delegates to outbox_io, FR #14135)."""
from __future__ import annotations

import errno
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(ROOT / "common" / "scripts"))
sys.path.insert(0, str(MON))

import intervene_assign as ia  # noqa: E402
import outbox_io  # noqa: E402


def _stub_dedupe(module):
    def filter_assign_lines_for_append(_outbox, lines, queue_home=None):
        return list(lines), []

    module.filter_assign_lines_for_append = filter_assign_lines_for_append
    return module


def test_fr14136_no_partial_batch_when_append_always_fails(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.txt"
    outbox.write_bytes(b"prefix\n")
    module = type("M", (), {})()
    monkeypatch.setattr(ia, "_assign_dedupe_module", lambda: _stub_dedupe(module))

    def always_denied(*_a, **_k):
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(outbox_io, "append_outbox_payload", always_denied)
    lines = [
        "PRIVMSG #bobiverse :!assign a b FR 1",
        "PRIVMSG #bobiverse :!assign c d FR 2",
    ]
    try:
        ia.append_outbox_lines(outbox, lines, pace_s=0)
        raise AssertionError("expected OSError")
    except OSError:
        pass
    assert outbox.read_bytes() == b"prefix\n"


def test_fr14136_locked_append_retries_permission_denied(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.txt"
    attempts = {"n": 0}
    real = outbox_io._append_bytes_share_safe

    def flaky_share(path, data):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise PermissionError(errno.EACCES, "Permission denied")
        return real(path, data)

    monkeypatch.setattr(outbox_io, "_append_bytes_share_safe", flaky_share)
    outbox_io.append_outbox_payload(
        outbox,
        b"PRIVMSG #bobiverse :!assign x y FR 9\n",
        retries=3,
        delay_s=0,
    )
    assert attempts["n"] >= 2
    assert b"!assign x y FR 9" in outbox.read_bytes()