"""MRB #11270: !seats ear hotpatch targets ircBob host, not walrus chair-only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "A !seats ear hotpatch is bob-ear.exe on the machine that runs ircBob. "
    "Walrus chairs ircJeeves only; do not look for ircBob there."
)
TIP = "<!-- harvest-tip:intake-in_ens_83f04f9679b5 -->"


def test_mrb11270_seats_ear_hotpatch_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof