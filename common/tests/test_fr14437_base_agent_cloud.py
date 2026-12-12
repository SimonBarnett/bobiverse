"""FR #14437: cloud seats resolve model/MCP from BaseAgent.Load(Bob), not models_webhook."""
from __future__ import annotations

import json
from pathlib import Path

import agent_start_mcps as asm
import base_agent as ba
import ear_cloud_workers as ecw

FIXTURE = {
    "agents": [
        {
            "agent": "Bob",
            "cli": "Grok Build",
            "model": "composer-2.5",
            "context": "256",
            "effort": "low",
            "mcps": {
                "bob-mcp": True,
                "plan-mcp": True,
                "priority-mcp": False,
                "jeeves-mcp": False,
            },
        }
    ]
}


def test_fr14437_base_agent_parse_enabled_mcps():
    row = ba.parse_models_json(json.dumps(FIXTURE), "Bob")
    assert row is not None
    assert row["model"] == "composer-2.5"
    assert set(row["enabledMcps"] or []) == {"bob-mcp", "plan-mcp"}


def test_fr14437_cloud_mcp_urls_from_mcp_hosts():
    servers = asm.cloud_seat_start_mcp_servers(FIXTURE, "Bob")
    urls = {s["name"]: s["url"] for s in servers}
    assert urls["skill-dag"] == ba.MCP_HOSTS["bob-mcp"]
    assert urls["plan"] == ba.MCP_HOSTS["plan-mcp"]
    assert "priority" not in urls


def test_fr14437_absent_mcps_map_yields_no_defaults():
    doc = {"agents": [{"agent": "Bob", "cli": "Grok Build", "model": "m"}]}
    assert asm.mcps_on_catalog_ids(doc, "Bob") == []


def test_fr14437_weights_agent_row_uses_lookup(monkeypatch):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {
            "cli": "Grok Build",
            "model": "composer-2.5",
            "mcpsOn": ["bob-mcp"],
        },
    )
    row = ecw.weights_agent_row("Bob")
    assert row["model"] == "composer-2.5"
    assert row["mcpsOn"] == ["bob-mcp"]


def test_fr14437_job_prompt_omits_skill_dag_when_off():
    p = ecw.job_prompt(
        "assign",
        "FR",
        "SimonBarnett/bobiverse",
        "1",
        skill_dag_on=False,
    )
    assert "skill-dag" not in p
    assert "FIRST use" not in p


def test_fr14437_empty_model_is_no_model(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {"cli": "Grok Build", "model": ""},
    )
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda env=None: tmp_path / "a.exe")
    (tmp_path / "a.exe").write_bytes(b"x")
    _model, _row, _exe, err = ecw.resolve_bob_ear_start()
    assert err == "no_model"