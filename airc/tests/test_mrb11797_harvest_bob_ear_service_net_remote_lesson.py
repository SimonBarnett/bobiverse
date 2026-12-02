"""MRB #11797: pin airc-service-net bob-ear remote smoke harvest tip (intake in_ens_a4bd8420c6cc)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_a4bd8420c6cc -->"
NEEDLE = (
    "airc-service-net remote control from the bob ear accepts STATUS, VERSION, "
    "and the allowlisted shell line Write-Output ping"
)


def test_mrb11797_bob_ear_service_net_remote_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 420]
    assert NEEDLE in window
    assert "code=usage shell Write-Output ping" in window
    assert "Full PowerShell is not on this host" in window