"""MRB #10543 pin: ear cloud cursor API key harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Ear cloud workers launch Cursor agent.cmd (Ultra weekly login). "
    "They do not POST api.cursor.com. NACK no_agent_cmd when agent.cmd is missing. "
    "CURSOR_API_KEY is stripped from the child."
)
TIP = "<!-- harvest-tip:intake-in_7cc709b39ec6462a -->"


def test_mrb10543_ear_cloud_credential_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof