"""MRB #10617 pin: apply_seat_gh GIT_CONFIG_VALUE_0 harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Empty GIT_CONFIG_VALUE_0 in agent_child_env breaks git; "
    "set credential helper only inside apply_seat_gh when a token exists."
)
TIP = "<!-- harvest-tip:intake-in_b7f7264cca5942f9 -->"


def test_mrb10617_apply_seat_gh_git_config_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof