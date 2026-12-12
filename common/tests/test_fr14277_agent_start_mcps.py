"""FR #14277: agent start loads only MCPs marked on (start-path fixture)."""
from __future__ import annotations

import json
from pathlib import Path

import agent_start_mcps as asm
import ear_cloud_workers as ecw


FIXTURE = {
    "mcps": [
        {"id": "plan-mcp"},
        {"id": "priority-mcp"},
        {"id": "bob-mcp"},
        {"id": "jeeves-mcp"},
    ],
    "agents": [
        {
            "agent": "Bob",
            "cli": "Grok Build",
            "model": "composer-2.5",
            "context": "256",
            "effort": "low",
            "mcps": {
                "bob-mcp": True,
                "plan-mcp": False,
                "priority-mcp": False,
                "jeeves-mcp": False,
            },
        }
    ],
}


def test_fr14277_launch_set_omits_off_mcp():
    names = asm.launch_mcp_runtime_names(FIXTURE, "Bob")
    assert "skill-dag" in names
    assert "plan" not in names
    assert "priority" not in names


def test_fr14277_start_path_writes_only_on_mcps(tmp_path: Path, monkeypatch):
    fixture = tmp_path / "models.json"
    fixture.write_text(json.dumps(FIXTURE), encoding="utf-8")
    monkeypatch.setenv("BOB_MODELS_FIXTURE", str(fixture))
    install = tmp_path / "bob"
    nick = "flamingo-cloud1"
    cfg = ecw.write_cloud_seat_start_config(install, nick)
    assert cfg is not None and cfg.is_file()
    doc = json.loads(cfg.read_text(encoding="utf-8"))
    server_names = {s.get("name") for s in doc.get("mcpServers") or []}
    assert server_names == {"skill-dag"}
    grok_cfg = install / "home" / "cloud-seats" / nick / "run" / "grok-home" / "config.toml"
    assert grok_cfg.is_file()
    grok_text = grok_cfg.read_text(encoding="utf-8")
    assert "[mcp_servers.skill-dag]" in grok_text
    assert "[mcp_servers.plan]" not in grok_text