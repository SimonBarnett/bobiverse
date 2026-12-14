"""MRB #14707 pin: monitor depends_on shadow lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-monitor" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_38ed8bc6b8c54eb2 -->"
NEEDLE = (
    "When jeeves/tools/monitor shadows depends_on, production gates must import parse_depends_on "
    "via fr_digest_auto_close or _load_common_depends_on path loaders---not bare from depends_on import"
)


def test_mrb14707_monitor_depends_shadow_lesson_contiguous_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not SKILL.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 420]