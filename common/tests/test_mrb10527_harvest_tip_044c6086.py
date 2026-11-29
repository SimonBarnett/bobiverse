"""MRB #10527 pin: vision-pack park harvest tip in fleet harvest book."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Vision-pack park MRB: run validate-vision-pack with --mocks-dir; "
    "Refs-only PRs keep parent FR open by design."
)
TIP = "<!-- harvest-tip:intake-in_ens_044c6086e01c -->"


def test_mrb10527_vision_pack_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof