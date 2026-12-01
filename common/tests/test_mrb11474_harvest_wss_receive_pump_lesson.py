"""MRB #11474: pin MarchHare WSS IRC framing + receive-pump lesson (intake in_ens_79380343912a)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "IRC-over-WebSocket is one IRC line per frame with no CR LF. "
    "Start the receive pump before PASS or ClientWebSocket goes Aborted."
)


def test_mrb11474_wss_receive_pump_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    idx = text.index(NEEDLE)
    assert text[idx : idx + len(NEEDLE)] == NEEDLE