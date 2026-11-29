"""FR #10514: doc worker gh push on .github/workflows without workflow OAuth scope."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "bob" / "docs" / "bob-worker.md"


def test_fr10514_worker_md_documents_workflow_scope_playbook():
    text = DOC.read_text(encoding="utf-8")
    assert "Worker `gh` push and workflow files (FR #10514)" in text
    assert ".github/workflows" in text
    assert "workflow scope" in text.lower() or "`workflow` scope" in text
    assert "config/github.token" in text
    assert "omit workflow YAML" in text or "omit workflow" in text.lower()