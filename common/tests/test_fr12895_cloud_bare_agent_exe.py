"""FR #12895 / intake #12929: cloud seats must never launch bare ``agent.exe``."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_launcher_invokes_bare_agent_exe_detects_name_only(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'hi'",
                "& 'agent.exe' --cwd 'C:\\wt' --trust -- $prompt",
            ]
        ),
        encoding="utf-8",
    )
    assert ecw.launcher_invokes_bare_agent_exe(launcher) is True


def test_launcher_invokes_bare_agent_exe_accepts_absolute_path(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    agent = tmp_path / "agent.exe"
    agent.write_bytes(b"MZ")
    launcher.write_text(
        f"& '{agent}' --cwd 'C:\\wt' --trust -- $prompt\n",
        encoding="utf-8",
    )
    assert ecw.launcher_invokes_bare_agent_exe(launcher) is False


def test_apply_grok_row_never_writes_bare_agent_exe(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text(
        "& 'C:\\agent\\agent.cmd' --trust --force --approve-mcps --workspace 'C:\\wt' -- $prompt\n",
        encoding="utf-8",
    )
    system = tmp_path / "system32"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))
    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: None)
    row = {"cli": "Grok Build", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.cmd"
    assert "agent.cmd" in launcher.read_text(encoding="utf-8")
    assert not ecw.launcher_invokes_bare_agent_exe(launcher)


def test_restore_cursor_launcher_template_clears_grok_cfg(tmp_path):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("& 'agent.exe' --cwd 'x'\n", encoding="utf-8")
    (rd / "grok-config.json").write_text("{}", encoding="utf-8")
    (rd / "launch-via.txt").write_text("agent.exe\n", encoding="utf-8")
    template = "& 'C:\\cursor\\agent.cmd' --trust -- $prompt\n"
    ecw._restore_cursor_launcher_template(launcher, template, rd)
    assert launcher.read_text(encoding="utf-8") == template
    assert not (rd / "grok-config.json").is_file()
    assert (rd / "launch-via.txt").read_text(encoding="utf-8").strip() == "agent.cmd"


def test_agent_exit_detail_maps_agent_exe_not_recognized(tmp_path):
    log = tmp_path / "agent.log"
    launcher = tmp_path / "launch-cursor.ps1"
    blob = (
        "The term 'agent.exe' is not recognized as the name of a cmdlet, "
        "function, script file, or operable program."
    )
    assert ecw.agent_exit_detail(1, [blob], log, launcher) == "The term 'agent.exe' is not recognized as a command"