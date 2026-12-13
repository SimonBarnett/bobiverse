"""MRB #14447: BobEar AgentMcpSeed maps published *-mcp ids to *-mcp.ntsa.uk hosts."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "bob" / "dotnet" / "BobEar.Host" / "AgentMcpSeed.cs"


def test_mrb14447_agent_mcp_seed_catalog_ids_and_remote_hosts():
    text = SRC.read_text(encoding="utf-8")
    for key in ("bob-mcp", "plan-mcp", "priority-mcp", "jeeves-mcp"):
        assert f'["{key}"]' in text
    assert "https://plan-mcp.ntsa.uk/mcp" in text
    assert "https://priority-mcp.ntsa.uk/mcp" in text
    assert "https://jeeves-mcp.ntsa.uk/mcp" in text
    assert "https://bob-mcp.ntsa.uk/mcp" in text