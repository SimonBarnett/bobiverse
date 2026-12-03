"""FR #13097: Grok Build agent.exe cloud launcher must approve project HTTP MCP (skill-dag)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_fr13097_grok_agent_exe_launcher_approves_mcps(tmp_path: Path, monkeypatch):
    ws = tmp_path / "bob"
    ws.mkdir()
    agent = tmp_path / "Users" / "op" / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda: agent)
    row = {"cli": "Grok", "model": "grok-4", "context": "", "effort": ""}
    rd = tmp_path / "run"
    rd.mkdir()
    launch = rd / "launch-cursor.ps1"
    launch.write_text(
        "& 'agent.cmd' --trust --force --approve-mcps --workspace 'x' -- $prompt\n",
        encoding="utf-8",
    )
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(ws), row)
    assert via == "agent.exe"
    script = launch.read_text(encoding="utf-8")
    assert "--approve-mcps" in script
    assert str(agent).replace("\\", "\\\\") in script or "agent.exe" in script