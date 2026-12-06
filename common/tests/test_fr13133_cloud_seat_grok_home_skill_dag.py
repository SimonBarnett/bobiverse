"""FR #13133: cloud MRB seats must seed bob-mcp skill-dag in seat grok-home config.toml."""
from __future__ import annotations

import json
from pathlib import Path

import bob_worker as bw
import ear_cloud_workers as ecw


def test_fr13133_write_grok_home_skill_dag_mcp_upserts_remote_url(tmp_path: Path):
    gh = tmp_path / "run" / "grok-home"
    gh.mkdir(parents=True)
    (gh / "config.toml").write_text("[ui]\npermission_mode = \"always-approve\"\n", encoding="utf-8")
    cfg = bw.write_grok_home_skill_dag_mcp_config(gh)
    assert cfg is not None and cfg.is_file()
    text = cfg.read_text(encoding="utf-8")
    assert bw.BOB_SKILL_MCP_URL in text
    assert "[mcp_servers.skill-dag]" in text
    assert "[ui]" in text


def test_fr13133_write_skill_dag_mcp_seeds_seat_grok_home(tmp_path: Path):
    ws = tmp_path / "wt"
    ws.mkdir()
    gh = tmp_path / "nick" / "run" / "grok-home"
    seat_profile = tmp_path / "profile"
    seat_profile.mkdir()
    ecw.write_skill_dag_mcp(str(ws), str(seat_profile), grok_home=str(gh))
    assert bw.BOB_SKILL_MCP_URL in (gh / "config.toml").read_text(encoding="utf-8")
    doc = json.loads((ws / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert doc["mcpServers"]["skill-dag"]["url"] == ecw.DAG_MCP_URL


def test_fr13133_helo_start_config_seeds_grok_home_mcp(tmp_path: Path):
    install = tmp_path / "bob"
    install.mkdir()
    nick = "marchhare-cloud1"
    cfg = ecw.write_cloud_seat_start_config(install, nick)
    assert cfg is not None and cfg.is_file()
    grok_cfg = install / "home" / "cloud-seats" / nick / "run" / "grok-home" / "config.toml"
    assert grok_cfg.is_file()
    assert ecw.DAG_MCP_URL in grok_cfg.read_text(encoding="utf-8")