"""MRB #13925: pin PA launcher diagnostics harvest lesson before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_22366e119be0 -->"
NEEDLE = (
    "Before opening a PA launcher diagnostics PR, check tip for FR #1022/#1023; "
    "Desktop install path is D:\\tools\\PriorityAgent"
)


def test_mrb13925_pa_launcher_lesson_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    pos = text.index(TIP)
    assert pos < eof
    window = text[pos : pos + 500]
    assert NEEDLE in window
    assert "vendor under C:\\ai\\bob\\vendor\\priority is SYSTEM-owned" in window