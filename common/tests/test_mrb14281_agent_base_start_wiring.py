"""MRB #14281: startup paths call agentBase lookup before MCP seed (hostile wiring)."""
from __future__ import annotations

from pathlib import Path

import agent_start_mcps as asm

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_mrb14281_seat_session_launch_seeds_grok_home_from_agent_row():
    text = (REPO_ROOT / "bob" / "dotnet" / "BobEar.Host" / "SeatSession.cs").read_text(
        encoding="utf-8"
    )
    i = text.index("var startRow = SeatModels.AgentRow")
    chunk = text[i : i + 400]
    assert "AgentMcpSeed.WriteGrokHomeMcps" in chunk
    assert "_weights.Agent" in chunk


def test_mrb14281_default_spawn_calls_agent_mcp_writer_before_popen():
    text = (REPO_ROOT / "bob" / "scripts" / "bob_worker.py").read_text(encoding="utf-8")
    i = text.index("def default_spawn")
    j = text.index("subprocess.Popen", i)
    chunk = text[i:j]
    assert "write_skill_dag_mcp_config_if_agent" in chunk
    assert "agent_start_mcps" in text[
        text.index("def write_skill_dag_mcp_config_if_agent") : text.index(
            "def write_cursor_skill_dag_mcp_config_if_agent"
        )
    ]


def test_mrb14281_all_mcps_off_omits_skill_dag_runtime():
    fixture = {
        "mcpCatalog": [{"id": "bob"}, {"id": "plan"}],
        "agents": [
            {
                "agent": "Bob",
                "model": "m",
                "mcps": {"bob-mcp": False, "plan-mcp": False},
            }
        ],
    }
    names = asm.launch_mcp_runtime_names(fixture, "Bob")
    assert "skill-dag" not in names
    assert "plan" not in names