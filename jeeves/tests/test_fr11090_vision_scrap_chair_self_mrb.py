"""FR #11090 / #11092: jeeves/VISION.md matches FR #10999 chair gate scrap (PR #11061)."""

from __future__ import annotations

from pathlib import Path

VISION = Path(__file__).resolve().parents[1] / "VISION.md"

STALE_ARCH = (
    "MRB self-exclusion machine-id when other machine live",
    "UAT dead-author inherit still uses nick_inherits_dead_seat",
)


def _section(heading: str, stop: str) -> str:
    text = VISION.read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.index(stop, start) if stop in text[start + len(heading) :] else len(text)
    return text[start:end]


def test_fr11090_vision_architecture_drops_scraped_chair_gates():
    arch = _section("## Architecture", "Trust:")
    for needle in STALE_ARCH:
        assert needle not in arch, f"stale gate still in Architecture: {needle!r}"
    assert "10999" in arch
    assert "worker MRB skill" in arch
    assert "11105" in arch


def test_fr11090_vision_success_s6_and_s3_measurement():
    success = _section("## Success", "LOCKED")
    assert "| S6 |" in success
    assert "10999" in success and "worker" in success.lower()
    assert "nick_inherits_dead_seat` absent (FR #10999)" in success
    assert "| S3 |" in success and "exact-seat" in success.lower()
    assert "| S4 |" in success


def test_fr11090_vision_locked_and_unknown():
    text = VISION.read_text(encoding="utf-8")
    locked = text[text.index("## LOCKED") : text.index("## UNKNOWN")]
    assert "nick_inherits_dead_seat" not in locked
    assert (
        "FR #10999: chair does not self-block MRB/UAT authors or recycle PID inherit"
        in locked
    )
    unk = text[text.index("## UNKNOWN") :]
    assert "UAT dead-author inherit" not in unk
    assert "ledger_blocks" in unk or "worker UAT skill" in unk