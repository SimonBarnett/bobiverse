"""FR priority-mcp#849: airc doc points at vendor-bump checklist before default switch."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "airc" / "docs" / "airc-priority-client.md"


def test_fr849_airc_doc_names_tag_vendor_flip_gate():
    text = DOC.read_text(encoding="utf-8")
    assert "### Thin CLI default switch gate (priority-mcp FR #849)" in text
    assert "airc-vendor-bump-before-prepare-default-checklist.md" in text
    assert "#10026" in text
    assert "#10029" in text
    assert "tag" in text.lower() and "vendor" in text.lower()