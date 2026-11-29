"""FR #10401: OAuth workflow scope playbook + dotnet test CI landed on main."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
SELF = ROOT / "bob" / "tests" / "test_fr10401_workflow_oauth_scope_playbook.py"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr10401_workflow_runs_dotnet_test():
    assert WF.is_file()
    text = _t(WF)
    assert "dotnet test" in text
    assert "BobWorkerNet.Tests" in text
    assert "dotnet_test_bob_worker_net=pass" in text or "dotnet test BobWorkerNet.Tests" in text


def test_fr10401_workflow_path_pin():
    text = _t(WF)
    assert "test_fr10401_workflow_oauth_scope_playbook.py" in text


def test_fr10401_docs_oauth_playbook():
    docs = _t(DOCS)
    assert "FR #10401" in docs
    assert "workflow" in docs.lower()
    assert "OAuth" in docs or "oauth" in docs
    assert "MRB" in docs


def test_fr10401_docs_reference_landed_mrb():
    docs = _t(DOCS)
    assert "#10403" in docs or "10403" in docs