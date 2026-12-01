"""FR #10975: harvest lesson must not say stall/needs-human stay unoffered (PR #10972)."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
SHOP_FR_NEEDLE = (
    "Open stall:, CLI nonzero-exit, via-intake GIVEUP/NACK, grok-context ops,"
    " TipForm online-zero-workers, needs-human, and mrb/mrb-pass/mrb-fail issues"
    " are shop FRs. Resync enqueues them."
)
FIX_BULLET_PREFIX = (
    "An MRB PASS already in done whose pull is still open and red on pytest-ascii-bom"
)


def test_fr10975_harvest_no_stall_needs_human_unoffered_contradiction():
    text = HARVEST.read_text(encoding="utf-8")
    assert SHOP_FR_NEEDLE in text
    idx = text.index(FIX_BULLET_PREFIX)
    end = text.find("\n", idx)
    bullet = text[idx:end]
    assert "stall receipts" not in bullet.lower()
    assert "needs-human stay unoffered" not in bullet.lower()
    assert "are shop FRs" in text
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")