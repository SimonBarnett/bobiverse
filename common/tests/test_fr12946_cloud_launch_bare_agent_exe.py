"""FR #12946: cloud launch-cursor.ps1 must never invoke bare agent.exe (redqueen GIVEUP)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_grok_launcher_uses_resolved_path_not_bare_name(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'p'",
                "Set-Location -LiteralPath 'C:\\wt'",
                "& 'C:\\Users\\u\\AppData\\Local\\cursor-agent\\agent.cmd' --trust --workspace 'C:\\wt' -- $prompt",
                "exit $LASTEXITCODE",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    interactive = tmp_path / "Users" / "Operator"
    agent = interactive / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    system = tmp_path / "system32"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))

    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: interactive)

    row = {"cli": "grok", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.exe"
    text = launcher.read_text(encoding="utf-8")
    assert "& 'agent.exe'" not in text
    assert str(agent) in text


def test_agent_exit_detail_powershell_cmdlet_not_found_is_launch_failed(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "\n".join(
            [
                "launch MRB SimonBarnett/bobiverse#12170",
                "At C:\\ai\\bob\\home\\cloud-seats\\redqueen-cloud1\\run\\launch-cursor.ps1:4 char:3",
                "+ & 'agent.exe' --cwd 'C:\\ai\\cloud-worktrees\\redqueen-cloud1-12170' --trus ...",
                "+ ~~~~~~~~~~~",
                "The term 'agent.exe' is not recognized as the name of a cmdlet, function, "
                "script file, or operable program.",
            ]
        ),
        encoding="utf-8",
    )
    launcher = tmp_path / "run" / "launch-cursor.ps1"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("& 'agent.exe'\n", encoding="utf-8")
    assert ecw.agent_exit_detail(1, [], log, launcher) == "launch_failed"


def test_grok_launcher_unmatched_invoke_line_keeps_agent_cmd_via(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("Invoke-Expression 'agent.exe'\n", encoding="utf-8")
    interactive = tmp_path / "Users" / "Operator"
    agent = interactive / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(interactive))

    row = {"cli": "grok", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.cmd"
    assert "Invoke-Expression" in launcher.read_text(encoding="utf-8")