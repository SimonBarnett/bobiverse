"""FR #14092: airc MSI CI must not replace hand-packed v4; optional dispatch version."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-airc-msi.yml"


def test_fr14092_workflow_dispatch_accepts_explicit_version():
    text = WF.read_text(encoding="utf-8")
    assert "inputs:" in text
    assert "version:" in text
    assert "github.event.inputs.version" in text
    assert "FR #14092" in text
    assert "hand-packed-major-release" in text
    assert "ci_artifact_only" in text
    assert "gh release create" not in text