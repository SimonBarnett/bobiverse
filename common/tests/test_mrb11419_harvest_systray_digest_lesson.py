"""MRB #11419: pin harvest systray icon + digest link lesson (intake in_ens_ef45307e94a3)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "Systray and Start Menu icons must be taken from the vendored jeeves-mcp JeevesAgent.exe"
)


def test_mrb11419_systray_digest_lesson_after_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert NEEDLE in text
    assert text.count(NEEDLE) == 1
    idx = text.index(NEEDLE)
    assert idx > eof
    assert "Digest issue/PR text must be a link." in text[idx : idx + 200]
    assert text.strip().endswith("Digest issue/PR text must be a link.")