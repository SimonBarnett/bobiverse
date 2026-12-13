"""Hostile MRB #13377: MEF digest folds !filter into unified !focus (docs PR merged #13377)."""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FEATURE = REPO / "jeeves" / "docs" / "feature-request-jeeves-net-mef-2026-12-05.md"
FR_INDEX = REPO / "jeeves" / "docs" / "fr-index-jeeves-net-mef-2026-12-05.md"


def test_mrb13377_fr_index_drops_standalone_filter_fr():
    text = FR_INDEX.read_text(encoding="utf-8")
    assert "#13343" not in text
    assert "command: filter" not in text.lower()
    assert "#13346" in text


def test_mrb13377_mef_inventory_no_filter_command():
    text = FEATURE.read_text(encoding="utf-8")
    start = text.index("- **Inventory:**")
    block = text[start : text.index("\n- **Failures:**", start)]
    assert "filter" not in block.split("Closed set:")[1].split("`!focus`")[0]
    assert "`!focus` is one part: bare `!focus` is the queue list" in block
    for token in ("`all`", "`fr`", "`mrb`", "`uat`"):
        assert token in block