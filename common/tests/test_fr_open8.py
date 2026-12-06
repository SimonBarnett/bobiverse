"""Pins for the last open Jeeves records that still have a product change."""
from __future__ import annotations

import ear_cloud_workers as ecw


def test_fr13131_composer_launch_does_not_call_agent_exe(tmp_path, monkeypatch):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(
        "& 'agent.exe' --cwd 'C:\\ai\\bob' --trust --model 'composer-2.5' -- $prompt\n",
        encoding="utf-8",
    )
    cmd = tmp_path / "agent.cmd"
    cmd.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_agent_cmd", lambda env=None: (str(cmd), str(tmp_path)))
    assert ecw.cursor_launcher_rejects_grok_exe(launcher.read_text(encoding="utf-8"))
    assert ecw.repair_cursor_launcher_exe(launcher) == "rewritten"
    text = launcher.read_text(encoding="utf-8")
    assert "agent.exe" not in text.lower()
    assert "agent.cmd" in text.lower()


def test_fr13131_missing_agent_cmd_fails_closed(tmp_path, monkeypatch):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text("& 'agent.exe' --trust --model 'composer-2.5'\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_agent_cmd", lambda env=None: ("", ""))
    assert ecw.repair_cursor_launcher_exe(launcher) == "missing"
    text = launcher.read_text(encoding="utf-8")
    assert "agent.exe" not in text.lower()
    assert "agent.cmd missing" in text
    assert "& '" not in text


def test_fr11967_command_not_found_is_launch_failed(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "FullyQualifiedErrorId : CommandNotFoundException\n",
        encoding="utf-8",
    )
    assert ecw.agent_exit_detail(1, [], log, tmp_path / "launch-cursor.ps1") == "CommandNotFoundException"
