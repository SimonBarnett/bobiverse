"""FR priority-mcp#849 / bobiverse#10029: vendor checklist; CLI default no longer gated."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "airc" / "docs" / "airc-priority-client.md"


def test_fr849_airc_doc_vendor_checklist_and_fr10029_retirement():
    text = DOC.read_text(encoding="utf-8")
    assert "### Prepare default (FR #10029)" in text
    assert "airc-vendor-bump-before-prepare-default-checklist.md" in text
    assert "#10029" in text
    assert "AIRC_PRIORITY_PREPARE_LEGACY=1" in text
    assert "Do not change airc prepare **defaults**" not in text