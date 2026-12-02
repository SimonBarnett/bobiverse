"""MRB #12026: monitor !bored mute lesson lives in bobiverse-jeeves-troubleshooting."""
from __future__ import annotations

from repo_layout import ROOT

SKILL = (
    ROOT
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-troubleshooting"
    / "SKILL.md"
)


def test_mrb12026_monitor_bored_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert "Non-chair monitor: `!bored` with no Jeeves reply" in text
    assert "DigestLockBusy" in text
    assert "Restart-Service ircJeeves" in text
    assert "never BobIrcd/Ergo" in text
    assert "FR #10463" in text
    assert "MRB #11980" in text
    assert "Do not park under `harvest/SKILL.md`" in text
    assert not SKILL.read_bytes().startswith(b"\xef\xbb\xbf")


def test_mrb12026_monitor_bored_distinct_from_operator_unverified_row():
    text = SKILL.read_text(encoding="utf-8")
    assert "Operator: Jeeves \"not responding\" but shop still assigns" in text
    assert text.index("Operator: Jeeves") < text.index("Non-chair monitor:")