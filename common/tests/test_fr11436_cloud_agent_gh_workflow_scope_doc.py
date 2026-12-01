"""FR #11436: Cursor cloud shop seats share fleet github.token OAuth; omit workflow YAML on push."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"
FR_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"


def test_fr11436_bob_ear_md_documents_cloud_workflow_scope_playbook():
    text = EAR_DOC.read_text(encoding="utf-8")
    assert "## Cloud agent `gh` push and workflow files (FR #11436)" in text
    assert "cloud" in text.lower()
    assert ".github/workflows" in text
    assert "workflow scope" in text.lower() or "`workflow` scope" in text
    assert "config/github.token" in text or "github.token" in text
    assert "omit workflow" in text.lower()


def test_fr11436_fr_skill_cloud_seats_workflow_scope_playbook():
    text = FR_SKILL.read_text(encoding="utf-8")
    assert "cloud" in text.lower()
    assert ".github/workflows" in text
    assert "workflow" in text.lower()
    assert "omit" in text.lower() or "MRB" in text