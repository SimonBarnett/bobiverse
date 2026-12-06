"""FR #12674: marchhare-cloud2 skill-dag MCP catalog empty (MRB harvest intake class)."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw
import ear_cloud_workers as ecw


def test_fr12674_intake_class_seeds_grok_config_and_launcher_approval(tmp_path: Path, monkeypatch):
    """Same wiring as FR #13104 / intake #12403: ``.grok/config.toml`` + ``--approve-mcps``."""
    ws = tmp_path / "bob"
    ws.mkdir()
    agent = tmp_path / "Users" / "op" / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda: agent)

    cfg = ecw.ensure_cloud_grok_skill_dag_mcp(str(ws))
    assert cfg is not None and cfg.is_file()
    assert ecw.DAG_MCP_URL in cfg.read_text(encoding="utf-8")

    rd = tmp_path / "run"
    rd.mkdir()
    launch = rd / "launch-cursor.ps1"
    launch.write_text("& 'agent.cmd' --trust --workspace 'x' -- $prompt\n", encoding="utf-8")
    row = {"cli": "Grok Build", "model": "grok-4", "context": "", "effort": ""}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(ws), row)
    assert via == "agent.exe"
    text = launch.read_text(encoding="utf-8")
    assert "--approve-mcps" in text


def test_fr12674_fr_job_prompt_join_delay_and_no_skill_dag_giveup():
    """Intake evidence: GetDynamicTools only ``cursor`` — FR continues via fallback, not GIVEUP."""
    prompt = ecw.job_prompt(
        "marchhare-cloud2: FR SimonBarnett/bobiverse#12674",
        "FR",
        "SimonBarnett/bobiverse",
        "12674",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud2\outbox.txt",
        "marchhare-cloud2",
        install_root=r"C:\ai\bob",
    )
    assert ecw.DAG_MCP_URL in prompt
    assert bw.skill_dag_join_delay_prose() in prompt
    assert "do not GIVEUP skill-dag-mcp-down" in prompt
    assert bw.skill_dag_cloud_fr_exempt_prose("SimonBarnett/bobiverse") in prompt


def test_fr12674_write_skill_dag_mcp_seeds_grok_and_cursor(tmp_path: Path):
    """Seat workspace prep must register skill-dag for Grok Build and Cursor launchers."""
    import json

    ws = tmp_path / "wt"
    ws.mkdir()
    seat_home = tmp_path / "profile"
    seat_home.mkdir()
    ecw.write_skill_dag_mcp(str(ws), str(seat_home))
    grok_cfg = ws / ".grok" / "config.toml"
    cursor_cfg = ws / ".cursor" / "mcp.json"
    assert grok_cfg.is_file() and ecw.DAG_MCP_URL in grok_cfg.read_text(encoding="utf-8")
    assert cursor_cfg.is_file()
    doc = json.loads(cursor_cfg.read_text(encoding="utf-8"))
    assert doc["mcpServers"]["skill-dag"]["url"] == ecw.DAG_MCP_URL