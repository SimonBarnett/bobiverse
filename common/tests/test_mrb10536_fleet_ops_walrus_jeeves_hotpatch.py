"""MRB #10536 pin: walrus jeeves.exe hotpatch needs both chair services cycled."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "When hotpatching walrus jeeves.exe, stop and start both ircJeeves and BobWebhooks; "
    "BobWebhooks is the --http-only holder of the same exe."
)
TIP = "<!-- harvest-tip:intake-in_ens_975d62fd1321 -->"


def test_mrb10536_walrus_jeeves_hotpatch_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof