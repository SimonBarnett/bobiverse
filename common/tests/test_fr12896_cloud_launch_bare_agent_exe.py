"""FR #12896: cloud seats must not launch bare agent.exe or mis-report exit_1."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import ear_cloud_workers as ecw


def test_cloud_launch_invocation_missing_detail_bare_agent_exe(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(
        "& 'agent.exe' --cwd 'C:\\wt' --trust -- $prompt\n",
        encoding="utf-8",
    )
    assert ecw.cloud_launch_invocation_missing_detail(launcher) == (
        "grok agent.exe not resolved to a path"
    )


def test_cloud_launch_invocation_missing_detail_resolved_path_ok(tmp_path):
    exe = tmp_path / "grok" / "agent.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(f"& '{exe}' --cwd wt --trust -- $prompt\n", encoding="utf-8")
    assert ecw.cloud_launch_invocation_missing_detail(launcher) == ""


def test_agent_exit_detail_maps_cmdlet_not_recognized_to_launch_failed(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "The term 'agent.exe' is not recognized as the name of a cmdlet, function, "
        "script file, or operable program.\n",
        encoding="utf-8",
    )
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text("& 'agent.exe'\n", encoding="utf-8")
    assert ecw.agent_exit_detail(1, [], log, launcher) == "The term 'agent.exe' is not recognized as a command"


def test_apply_bob_row_uses_single_resolved_path(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("& 'agent.cmd' --trust\n", encoding="utf-8")
    agent = tmp_path / "Users" / "op" / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")

    monkeypatch.setattr(ecw, "_resolve_grok_agent_exe", lambda: agent)
    row = {"cli": "grok", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.exe"
    first = launcher.read_text(encoding="utf-8").splitlines()[0]
    assert str(agent) in first or str(agent).replace("\\", "\\\\") in first
    assert "& 'agent.exe'" not in first