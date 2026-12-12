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
    import agent_base_cli as abc

    seen: list[str] = []

    def _fake_lookup(name: str, *, env=None):
        seen.append(name)
        return {
            "cli": "Grok Build",
            "model": "composer-2.5",
            "mcpsOn": ["bob-mcp"],
            "error": "",
        }

    monkeypatch.setattr(abc, "lookup_agent", _fake_lookup)
    row = ecw.weights_agent_row("Bob")
    assert seen == ["Bob"]
    assert row["model"] == "composer-2.5"
    assert row["mcpsOn"] == ["bob-mcp"]


def test_fr14437_base_agent_load_surfaces_models_get_failure(monkeypatch):
    def _boom(**_kwargs):
        raise RuntimeError("GET models failed: 503")

    monkeypatch.setattr(ba, "fetch_models_document", _boom)
    row = ba.load("Bob")
    assert row["error"].startswith("GET models failed")
    assert row["model"] == ""


def test_fr14437_write_plan_mcp_creates_grok_home_without_skill_dag(tmp_path):
    grok_home = tmp_path / "grok-home"
    asm.write_agent_mcps_for_start(
        agent_name="Bob",
        workspace=tmp_path / "ws",
        grok_home=grok_home,
        doc={
            "agents": [
                {
                    "agent": "Bob",
                    "cli": "Grok Build",
                    "model": "m",
                    "mcps": {"bob-mcp": False, "plan-mcp": True},
                }
            ]
        },
    )
    assert grok_home.is_dir()
    text = (grok_home / "config.toml").read_text(encoding="utf-8")
    assert "plan-mcp.ntsa.uk" in text
    assert "[mcp_servers.skill-dag]" not in text


def test_fr14437_cloud_mef_prompt_omits_skill_dag_when_off():
    p = ecw.cloud_mef_job_prompt(
        "assign",
        "FR",
        "SimonBarnett/bobiverse",
        "1",
        skill_dag_on=False,
    )
    assert "skill-dag" not in p
    assert "FIRST use" not in p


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