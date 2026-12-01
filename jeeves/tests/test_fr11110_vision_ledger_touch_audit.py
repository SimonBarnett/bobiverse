"""FR #11110: jeeves/VISION.md matches FR #11105 audit-only ledger touch + FR-7."""
from __future__ import annotations

from pathlib import Path

VISION = Path(__file__).resolve().parents[1] / "VISION.md"


def _text() -> str:
    raw = VISION.read_bytes()
    assert raw[:3] != b"\xef\xbb\xbf"
    return raw.decode("utf-8")


def test_fr11110_vision_architecture_no_touch_offer_block():
    text = _text()
    arch = text.split("## Architecture", 1)[1].split("## Screens", 1)[0]
    low = arch.lower()
    assert "fr/mrb cycle) blocks offer" not in low
    assert "uat self-touch" not in low or "audit" in low
    assert "FR #11105" in arch
    assert "audit" in low
    assert "giveup" in low


def test_fr11110_vision_repo_uat_escalate_not_touch_driven():
    text = _text()
    arch = text.split("## Architecture", 1)[1].split("## Screens", 1)[0]
    assert "all-self-uat" not in arch.lower()
    assert "FR #2939" in arch


def test_fr11110_vision_s6_no_ledger_touch_fail():
    success = _text().split("## Success", 1)[1].split("## Shape", 1)[0]
    s6 = success.split("| S6 |", 1)[1].split("| S", 1)[0]
    assert "ledger-touch" not in s6.lower()


def test_fr11110_unknown_self_uat_settled():
    unknown = _text().split("## UNKNOWN", 1)[1]
    assert "ledger fr/mrb touches or moves" not in unknown.lower()