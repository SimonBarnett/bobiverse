"""FR #14135: intervene_assign must not leave partial !assign batches on Errno 13."""
from __future__ import annotations

import errno
import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
sys.path.insert(0, str(MON))

import intervene_assign as ia  # noqa: E402
import outbox_io  # noqa: E402


def _fixture_two_assigns():
    return {
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"},
            {"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"},
        ],
        "offerable_for_live_seats": 2,
        "unaccepted": [
            {"repo": "SimonBarnett/bobiverse", "task": "MRB", "id": "#14082"},
            {"repo": "SimonBarnett/bobiverse", "task": "MRB", "id": "#14084"},
        ],
    }


def test_fr14135_append_batch_retries_then_writes_all(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.txt"
    outbox.write_text("PRIVMSG #bobiverse :prior\n", encoding="utf-8")
    calls = {"n": 0}
    real = outbox_io._append_bytes_share_safe

    def patched(path, data):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(13, "Permission denied")
        return real(path, data)

    monkeypatch.setattr(outbox_io, "_append_bytes_share_safe", patched)
    lines = [
        "PRIVMSG #bobiverse :!assign flamingo-cursor1 SimonBarnett/bobiverse MRB 14082",
        "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14084",
    ]
    written, _skipped = ia.append_outbox_lines(outbox, lines, pace_s=0)
    assert len(written) == 2
    text = outbox.read_text(encoding="utf-8")
    assert "prior" in text
    assert "14082" in text and "14084" in text
    assert text.count("!assign") == 2


def test_fr14135_no_partial_batch_when_append_always_fails(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.txt"
    outbox.write_text("existing\n", encoding="utf-8")

    def always_denied(*_a, **_k):
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(outbox_io, "append_outbox_payload", always_denied)
    lines = [
        "PRIVMSG #bobiverse :!assign a SimonBarnett/bobiverse MRB 1",
        "PRIVMSG #bobiverse :!assign b SimonBarnett/bobiverse MRB 2",
    ]
    try:
        ia.append_outbox_lines(outbox, lines, pace_s=0)
        raise AssertionError("expected OSError")
    except OSError:
        pass
    assert outbox.read_text(encoding="utf-8") == "existing\n"


def test_fr14135_intervene_from_report_single_locked_payload(tmp_path, monkeypatch):
    report = _fixture_two_assigns()
    outbox = tmp_path / "outbox.txt"
    payloads: list[bytes] = []
    real = outbox_io.append_outbox_payload

    def capture(path, payload, **kwargs):
        payloads.append(payload)
        return real(path, payload, **kwargs)

    monkeypatch.setattr(outbox_io, "append_outbox_payload", capture)
    payload = ia.intervene_from_report(
        report,
        outbox=outbox,
        dry_run=False,
        pace_s=0,
        offerable_fn=lambda _row, _nick: True,
    )
    assert payload["written_count"] == 2
    assert len(payloads) == 1
    assert b"14082" in payloads[0] and b"14084" in payloads[0]