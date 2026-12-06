"""FR #12403: marchhare-cloud2 Grok Build must see skill-dag in GetDynamicTools (intake class #12392)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_fr12403_intake_issue_class_seeds_grok_config_and_launcher_approval(tmp_path: Path, monkeypatch):
    """Same fix as FR #13104 / #12418: `.grok/config.toml` + `--approve-mcps` before agent.exe."""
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
    assert str(agent).replace("\\", "\\\\") in text or str(agent) in text