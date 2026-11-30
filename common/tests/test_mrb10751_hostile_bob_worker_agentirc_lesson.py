"""MRB #10751 pin: bobiverse-bob-worker harvest tip on AgentArgvPassthrough + self-test listen."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LESSONS = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"
NEEDLE = (
    "Strip host bob-worker-net.exe from AgentArgvPassthrough; "
    "self-test must load listen.txt into ListenMatcher not empty CliHost.Matcher"
)
TIP = "<!-- harvest-tip:intake-in_65111af18a92412a -->"


def test_mrb10751_agentirc_lesson_before_eof():
    text = LESSONS.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof