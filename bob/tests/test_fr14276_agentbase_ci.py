"""FR #14276: agentBase.dll CI workflow pins."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-agentbase.yml"


def test_fr14276_build_agentbase_workflow_exists():
    text = WF.read_text(encoding="utf-8")
    assert "agentBase.Tests" in text
    assert "build-agentbase" in text