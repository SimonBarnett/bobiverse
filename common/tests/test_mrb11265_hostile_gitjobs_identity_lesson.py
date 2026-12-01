"""MRB #11265: pin harvest lesson after gitjobs HTTP _identity normalization (FR #11253)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_a92c9df8cb5f -->"
NEEDLE = (
    "After gitjobs writer normalization FR, pin HTTP _identity and DELETE bare ids; "
    "GET query filters may still need a follow-up FR."
)


def test_mrb11265_gitjobs_identity_lesson_before_eof():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof