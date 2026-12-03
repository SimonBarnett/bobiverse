"""FR #13104: cloud Grok seats must seed skill-dag and launch with --approve-mcps."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


MARCHHARE_STYLE_LAUNCH = "\n".join(
    [
        "$ErrorActionPreference = 'Stop'",
        "$prompt = 'hi'",
        "Set-Location -LiteralPath 'C:\\ai\\bob'",
        "$agent = Join-Path $env:USERPROFILE '.grok\\bin\\agent.exe'",
        "& $agent --cwd 'C:\\ai\\bob' --trust --model 'composer-2.5' -- $prompt",
        "exit $LASTEXITCODE",
    ]
) + "\n"


def test_fr13104_ensure_launcher_patches_dollar_agent_without_approve_mcps(tmp_path: Path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(MARCHHARE_STYLE_LAUNCH, encoding="utf-8")
    assert ecw.ensure_cloud_launcher_skill_dag(launcher) is True
    text = launcher.read_text(encoding="utf-8")
    assert "--approve-mcps" in text
    assert "--force" in text


def test_fr13104_cursor_worker_argv_seeds_grok_config_toml(tmp_path: Path, monkeypatch):
    ws = tmp_path / "bob"
    ws.mkdir()
    rd = tmp_path / "run"
    exe = tmp_path / "agent.cmd"
    exe.write_text("@echo off\n", encoding="utf-8")
    argv = ecw.cursor_worker_argv(str(exe), str(ws), "prompt", rd, mcp_home=str(tmp_path / "home"))
    assert argv
    cfg = ws / ".grok" / "config.toml"
    assert cfg.is_file()
    assert ecw.DAG_MCP_URL in cfg.read_text(encoding="utf-8")
    launch = rd / "launch-cursor.ps1"
    assert "--approve-mcps" in launch.read_text(encoding="utf-8")


def test_fr13104_grok_row_writes_config_toml_and_approves_mcps(tmp_path: Path, monkeypatch):
    ws = tmp_path / "bob"
    ws.mkdir()
    agent = tmp_path / "Users" / "op" / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda: agent)
    row = {"cli": "Grok Build", "model": "grok-4", "context": "", "effort": ""}
    rd = tmp_path / "run"
    rd.mkdir()
    launch = rd / "launch-cursor.ps1"
    launch.write_text(
        "& 'agent.cmd' --trust --force --approve-mcps --workspace 'x' -- $prompt\n",
        encoding="utf-8",
    )
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(ws), row)
    assert via == "agent.exe"
    assert ecw.DAG_MCP_URL in (ws / ".grok" / "config.toml").read_text(encoding="utf-8")
    assert "--approve-mcps" in launch.read_text(encoding="utf-8")