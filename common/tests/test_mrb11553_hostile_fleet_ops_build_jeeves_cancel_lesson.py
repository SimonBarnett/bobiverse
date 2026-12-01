"""MRB #11553: cancelled build-jeeves local dist jeeves.exe lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "When build-jeeves cancels before upload, install the local dist\\jeeves.exe "
    "(jeeves-build\\dist\\jeeves.exe), not jeeves-build-out\\jeeves.exe"
)
TIP = "<!-- harvest-tip:intake-in_ens_d73cb4a29a3f -->"


def test_mrb11553_build_jeeves_cancel_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.rindex("<!-- harvest-lessons-eof -->")
    assert text.strip().endswith("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof