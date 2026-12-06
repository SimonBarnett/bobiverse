"""FR #12854: cloud launch-cursor.ps1 must not call bare agent.exe; map PS not-found to launch_failed."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_agent_exit_detail_powershell_term_not_recognized(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "The term 'agent.exe' is not recognized as the name of a cmdlet, "
        "function, script file, or operable program.\n",
        encoding="utf-8",
    )
    launcher = tmp_path / "run" / "launch-cursor.ps1"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("& 'agent.exe'", encoding="utf-8")
    assert ecw.agent_exit_detail(1, [], log, launcher) == "The term 'agent.exe' is not recognized as a command"


def test_cloud_launcher_bare_agent_exe_unresolved(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(
        "$ErrorActionPreference = 'Stop'\n& 'agent.exe' --cwd 'C:\\wt'\n",
        encoding="utf-8",
    )
    assert ecw.cloud_launcher_has_unresolved_grok_exe(launcher) is True


def test_cloud_launcher_absolute_grok_exe_ok(tmp_path):
    exe = tmp_path / "agent.exe"
    exe.write_bytes(b"MZ")
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(f"& '{exe}' --cwd 'C:\\wt'\n", encoding="utf-8")
    assert ecw.cloud_launcher_has_unresolved_grok_exe(launcher) is False


def test_grok_agent_exe_for_launcher_never_bare_name(tmp_path, monkeypatch):
    system = tmp_path / "system32"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))
    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: None)
    assert ecw._grok_agent_exe_for_launcher() is None