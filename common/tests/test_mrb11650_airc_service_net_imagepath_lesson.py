"""MRB #11650: airc-service-net ImagePath harvest tip (intake in_ens_4879bd2464e5)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc/.grok/skills/bobiverse-airc/SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_4879bd2464e5 -->"
NEEDLE = (
    "Without --log-file the host writes no console log and Home falls back "
    "to the service-account profile"
)


def test_mrb11650_airc_service_net_imagepath_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 520]
    assert "airc-service-net is the SCM host" in window
    assert "--log-file" in window
    assert "--home" in window and "--password-file" in window
    assert NEEDLE in window