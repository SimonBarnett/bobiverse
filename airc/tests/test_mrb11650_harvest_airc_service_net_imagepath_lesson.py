"""MRB #11650: pin airc-service-net ImagePath harvest tip (intake in_ens_4879bd2464e5)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_4879bd2464e5 -->"
NEEDLE = "Install-AircConsole must put --home, --password-file, --machine, --shop-mode auto, --sasl and --log-file on ImagePath"


def test_mrb11650_airc_service_net_imagepath_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "AIRC_SELFTEST=0" in window