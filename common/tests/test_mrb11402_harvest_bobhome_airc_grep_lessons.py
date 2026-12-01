"""MRB #11402: pin harvest lessons BobHome launcher pair + AIRC grep before resolver FR."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR_AIRC = "<!-- harvest-tip:intake-in_ens_d72488d0234e -->"
NEEDLE_AIRC = (
    "grep main for Resolve-BobiverseAircServiceControlScript and test_fr11382"
)

ANCHOR_BOBHOME = "<!-- harvest-tip:intake-in_ens_22f6a932622b -->"


def test_mrb11402_airc_grep_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not SKILL.read_bytes().startswith(bytes.fromhex("efbbbf"))
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR_AIRC) == 1
    start = text.index(ANCHOR_AIRC)
    assert start < eof
    window = text[start : start + 320]
    assert NEEDLE_AIRC in window


def test_mrb11402_bobhome_launcher_pair_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR_BOBHOME) == 1
    start = text.index(ANCHOR_BOBHOME)
    assert start < eof
    window = text[start : start + 520]
    assert "ParameterBindingException BobHome" in window
    assert "Select-BobEarLaunch.ps1 must ship as a pair" in window
    assert "sync-done log is not proof" in window
