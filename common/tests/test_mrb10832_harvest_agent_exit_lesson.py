"""MRB #10832 pin: harvest lesson for agent_exit infra-soft + idle-push ghost nicks."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_6d42968f65e34062 -->"
NEEDLE = (
    "Treat reason=agent_exit like FR8375 infra-soft; idle-push must not target worker_list ghosts"
)


def test_mrb10832_agent_exit_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof