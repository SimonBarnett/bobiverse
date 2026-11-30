"""MRB #10859 hostile: fold-main + drop sibling-owned harvest tips when bundling."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "fold main when intake bundles bullets already on main; "
    "drop tips owned by open sibling harvest PRs"
)
ANCHOR = "harvest-tip:intake-in_ens_80e697314b3e"
PRIOR = "harvest-tip:intake-in_0cb058627a80442f"


def test_mrb10859_hostile_fold_sibling_dedupe_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(ANCHOR) < text.index(NEEDLE) < eof
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")