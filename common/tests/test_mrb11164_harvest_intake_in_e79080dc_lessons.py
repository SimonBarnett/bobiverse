"""MRB #11164: six new harvest tips before eof (post main fold; excludes in_56e64143 on main)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIPS = (
    ("<!-- harvest-tip:intake-in_58e522d518764c11 -->", "GrokMcpBootstrap dryRun must not call live grok mcp list"),
    ("<!-- harvest-tip:intake-in_6eb7c9afcb9f4df5 -->", "bored-latency cloud nicks: honor digest seat_target=0 from ear suppress"),
    ("<!-- harvest-tip:intake-in_9629d33d99cf4683 -->", "Wire new Jeeves monitor checks via tools/monitor/*.py"),
    ("<!-- harvest-tip:intake-in_b8122f6ec8984db2 -->", "Static pins for PowerShell -in tuples must use regex"),
    ("<!-- harvest-tip:intake-in_e52905a56d11434c -->", "Test-BobiverseSamePath + ARP) before skip-newer-install"),
    ("<!-- harvest-tip:intake-in_e79080dc02874c82 -->", "Install-FlamingoBobTipCatchUp order worker,tray,ear"),
)


def test_mrb11164_intake_lessons_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor, needle in TIPS:
        assert text.count(anchor) == 1, anchor
        start = text.index(anchor)
        assert start < eof, anchor
        assert needle in text[start : start + 280], (anchor, needle)