"""FR #13577: fleet-ops harvest-tip blocks must sit before harvest-lessons-eof."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
EOF = "<!-- harvest-lessons-eof -->"


def test_fr13577_fleet_ops_single_eof_no_tips_after():
    text = SKILL.read_text(encoding="utf-8")
    assert text.count(EOF) == 1, "fleet-ops SKILL must have exactly one harvest-lessons-eof"
    eof_idx = text.index(EOF)
    tail = text[eof_idx + len(EOF) :]
    assert "<!-- harvest-tip:" not in tail, "harvest-tip markers must not follow eof"


def test_fr13577_fleet_ops_pins_relocated_tips():
    text = SKILL.read_text(encoding="utf-8")
    eof_idx = text.index(EOF)
    before_eof = text[:eof_idx]
    assert "harvest-tip:intake-in_ens_d73cb4a29a3f" in before_eof
    assert "harvest-tip:intake-fr-12364" in before_eof