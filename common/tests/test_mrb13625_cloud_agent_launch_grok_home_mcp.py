"""MRB #13625: cloud agent launch must seed skill-dag in seat grok-home before start."""
from __future__ import annotations

from repo_layout import ROOT


def test_mrb13625_cloud_assign_launch_passes_grok_home_to_write_skill_dag_mcp():
    text = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
    idx = text.index('child_env["BOB_SKILL_MCP_URL"] = DAG_MCP_URL')
    chunk = text[idx : idx + 400]
    assert "write_skill_dag_mcp(" in chunk
    assert 'grok_home=str(run_dir / "grok-home")' in chunk