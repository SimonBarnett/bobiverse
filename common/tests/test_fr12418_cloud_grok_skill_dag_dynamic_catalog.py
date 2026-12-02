"""FR #12418: Grok Build cloud seats must seed skill-dag before agent.exe (not only mcp.json)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_fr12418_grok_row_writes_project_config_toml(tmp_path: Path, monkeypatch):
  ws = tmp_path / "bob"
  ws.mkdir()
  row = {"cli": "Grok", "model": "composer-2.5", "context": "200", "effort": "low"}
  monkeypatch.setattr(ecw, "weights_agent_row", lambda *_a, **_k: row)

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