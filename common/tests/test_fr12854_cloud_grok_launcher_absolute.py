"""FR #12854: cloud Grok launcher rewrite must use an absolute agent.exe path, never bare."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_grok_row_launcher_never_bare_agent_exe(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    agent_cmd = r"C:\Users\cloud\AppData\Local\cursor-agent\agent.cmd"
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'hi'",
                f"& '{agent_cmd}' --trust --workspace 'C:\\wt' -- $prompt",
                "exit $LASTEXITCODE",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    interactive = tmp_path / "Users" / "Operator"
    grok_exe = interactive / ".grok" / "bin" / "agent.exe"
    grok_exe.parent.mkdir(parents=True)
    grok_exe.write_bytes(b"MZ")

    import bobreport

    system = tmp_path / "systemprofile"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))
    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: interactive)

    row = {"cli": "grok", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    text = launcher.read_text(encoding="utf-8")
    first = next(line for line in text.splitlines() if line.startswith("& '"))
    assert via == "agent.exe"
    assert not first.startswith("& 'agent.exe'")
    assert str(grok_exe) in first


def test_grok_row_without_resolved_exe_keeps_agent_cmd_line(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    agent_cmd = r"C:\Users\cloud\AppData\Local\cursor-agent\agent.cmd"
    launcher = rd / "launch-cursor.ps1"
    original = f"& '{agent_cmd}' --trust --workspace 'C:\\wt' -- $prompt\n"
    launcher.write_text(original, encoding="utf-8")
    import bobreport

    system = tmp_path / "systemprofile"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))
    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: None)
    row = {"cli": "grok", "model": "grok-4", "context": "", "effort": ""}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.cmd"
    assert launcher.read_text(encoding="utf-8") == original