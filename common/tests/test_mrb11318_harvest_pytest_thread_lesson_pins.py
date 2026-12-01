"""MRB #11318: pin harvest lesson after Start-Job trace flake (MRB #11307 / fix #11316)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_0771f2d3c69b -->"
NEEDLE = (
    "append async files with a Python thread, not Start-Job inside powershell -Command"
)


def test_mrb11318_pytest_ps_thread_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(200, len(NEEDLE) + 32)]
    assert NEEDLE in window