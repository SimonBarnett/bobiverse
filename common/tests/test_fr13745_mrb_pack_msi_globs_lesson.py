"""FR #13745: MRB pack-script MSI glob lesson lives in bobiverse-bob-job-mrb (MOVED from harvest)."""
from __future__ import annotations

from repo_layout import ROOT

SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_bf4aeb601c37"
NEEDLE = (
    "forbid MSI/chair globs (`jeeves-*.msi`), not bare `jeeves-*` "
    "when the recipe ships `jeeves-agent-AGENTS.md`"
)


def test_fr13745_mrb_pack_msi_globs_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not SKILL.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < text.index(NEEDLE) < eof
    assert "Do not park under `common/.grok/skills/harvest`" in text