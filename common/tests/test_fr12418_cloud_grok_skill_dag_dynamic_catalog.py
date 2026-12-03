"""FR #12418 / intake #13053/#13064: Grok Build cloud seats must seed skill-dag before agent.exe."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_fr12418_grok_row_writes_project_config_toml(tmp_path: Path, monkeypatch):
    ws = tmp_path / "bob"
    ws.mkdir()
    agent = tmp_path / "Users" / "op" / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda: agent)
    row = {"cli": "Grok", "model": "grok-4", "context": "200", "effort": "low"}

    rd = tmp_path / "run"
    rd.mkdir()
    launch = rd / "launch-cursor.ps1"
    launch.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'hi'",
                f"Set-Location -LiteralPath '{ws}'",
                "& 'C:\\fake\\agent.cmd' --trust --force --approve-mcps --workspace 'x' -- $prompt",
                "exit $LASTEXITCODE",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(ws), row)
    assert via == "agent.exe"
    cfg = ws / ".grok" / "config.toml"
    assert cfg.is_file()
    assert ecw.DAG_MCP_URL in cfg.read_text(encoding="utf-8")
    script = launch.read_text(encoding="utf-8")
    assert "agent.cmd" not in script
    assert "agent.exe" in script or "agent" in script
    assert "--approve-mcps" in script
    assert "--force" in script


def test_fr12418_cursor_row_keeps_agent_cmd_mcp_json_only(tmp_path: Path, monkeypatch):
    ws = tmp_path / "repo"
    ws.mkdir()
    row = {"cli": "cursor", "model": "composer-2", "context": "", "effort": ""}
    rd = tmp_path / "run"
    rd.mkdir()
    launch = rd / "launch-cursor.ps1"
    launch.write_text(
        "& 'agent.cmd' --trust --force --approve-mcps --workspace 'x' -- $prompt\n",
        encoding="utf-8",
    )

    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(ws), row)
    assert via == "agent.cmd"
    assert not (ws / ".grok" / "config.toml").exists()
    assert "agent.cmd" in launch.read_text(encoding="utf-8")


def test_fr13053_write_skill_dag_mcp_seeds_cursor_and_grok(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir()
    mcp = ecw.write_skill_dag_mcp(str(ws), str(tmp_path / "home"))
    assert mcp is not None
    grok_cfg = ws / ".grok" / "config.toml"
    assert grok_cfg.is_file()
    assert ecw.DAG_MCP_URL in grok_cfg.read_text(encoding="utf-8")
    cursor_cfg = ws / ".cursor" / "mcp.json"
    assert cursor_cfg.is_file()
    assert ecw.DAG_MCP_URL in cursor_cfg.read_text(encoding="utf-8")