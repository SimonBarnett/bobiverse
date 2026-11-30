"""FR #10412: build-bob-worker-net.yml runs --selftest-opencode after publish."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"


def test_fr10412_workflow_paths_include_opencode_tests():
    text = WF.read_text(encoding="utf-8")
    assert "test_fr9809_opencode_spawn_fuel.py" in text
    assert "test_fr10412_workflow_opencode_selftest.py" in text


def test_fr10412_workflow_runs_selftest_opencode():
    text = WF.read_text(encoding="utf-8")
    assert "--selftest-opencode" in text
    assert "selftest_opencode=ok" in text
    assert "9809" in text