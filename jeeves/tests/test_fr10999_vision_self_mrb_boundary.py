"""FR #11092: jeeves VISION reflects FR #10999 self-MRB boundary (worker skill, not chair)."""
from __future__ import annotations

from pathlib import Path

VISION = Path(__file__).resolve().parents[1] / "VISION.md"


def _text() -> str:
    raw = VISION.read_bytes()
    assert raw[:3] != b"\xef\xbb\xbf"
    return raw.decode("utf-8")


def test_fr10999_vision_architecture_no_stale_self_mrb_gates():
    text = _text()
    arch = text.split("## Architecture", 1)[1].split("## Screens", 1)[0]
    low = arch.lower()
    assert "mrb self-exclusion" not in low
    assert "nick_inherits_dead_seat" not in low
    assert "FR #10999" in arch
    assert "worker" in low
    assert "self-mrb" in low or "self mrb" in low


def test_fr10999_vision_architecture_ledger_blocks_residual():
    text = _text()
    arch = text.split("## Architecture", 1)[1].split("## Screens", 1)[0]
    low = arch.lower()
    assert (
        "ledger_blocks" in arch
        or "ledger blocks" in low
        or ("durable ledger" in low and "fr #11105" in arch.lower())
    )


def test_fr10999_vision_success_s6_and_s3():
    text = _text()
    success = text.split("## Success", 1)[1].split("## Shape", 1)[0]
    assert "| S6 |" in success
    assert "FR #10999" in success
    assert "worker" in success.lower()
    assert "| S3 |" in success
    assert "nick_inherits_dead_seat" in success
    assert "absent" in success.lower()
    assert "| S4 |" in success
    assert "exact-seat" in success.lower() or "exact-seat" in success