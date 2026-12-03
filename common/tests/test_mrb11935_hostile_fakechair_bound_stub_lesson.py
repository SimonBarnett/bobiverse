"""MRB #11935 hostile: pin FakeChair bound-caller sync stub harvest lesson."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_ec51afdcd3c34e8a"
NEEDLE = (
    "When Client gains a method called only from a bound production method, "
    "every FakeChair that binds that caller must stub the new method "
    "synchronously for unit tests."
)


def test_mrb11935_hostile_fakechair_bound_stub_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    idx = text.index(NEEDLE)
    assert text.index(ANCHOR) < idx < text.index("<!-- harvest-lessons-eof -->")