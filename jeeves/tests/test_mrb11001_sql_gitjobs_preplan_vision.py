"""MRB #11001: theme vision doc must use proper mermaid fences and unpinned labels."""
from __future__ import annotations

from pathlib import Path

VISION = (
    Path(__file__).resolve().parents[2]
    / "jeeves"
    / "docs"
    / "feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md"
)


def test_mrb11001_preplan_vision_mermaid_fence():
    text = VISION.read_text(encoding="utf-8")
    assert "```mermaid" in text, "theme vision must open a mermaid block with ```mermaid"
    assert "flowchart TB" in text
    assert "\n`mermaid\n" not in text, "single-backtick mermaid fence is invalid"


def test_mrb11001_preplan_vision_unpinned_labels():
    text = VISION.read_text(encoding="utf-8")
    assert "require_machine: walrus" in text
    assert "needs-walrus" in text
    assert "bobreport.py" in text