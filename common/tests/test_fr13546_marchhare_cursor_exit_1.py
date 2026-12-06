"""FR #13546: marchhare-cursor1 GIVEUP exit_1 from bare agent.exe + composer-2.5."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

# agent.log / model stdout from SimonBarnett/bobiverse#13546 (marchhare-cursor1).
MARCHHARE_CURSOR1_LAUNCH_LINE = (
    "& 'agent.exe' --cwd 'C:\\ai\\jeeves-mcp' --trust --model 'composer-2.5'"
)


def test_fr13546_evidence_launcher_is_bare_agent_exe(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                "$prompt = 'job'",
                MARCHHARE_CURSOR1_LAUNCH_LINE + " -- $prompt",
            ]
        ),
        encoding="utf-8",
    )
    assert ecw.launcher_invokes_bare_agent_exe(launcher) is True
    assert ecw.cursor_launcher_rejects_grok_exe(launcher.read_text(encoding="utf-8"))


def test_fr13546_composer_line_repaired_to_agent_cmd(tmp_path, monkeypatch):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(MARCHHARE_CURSOR1_LAUNCH_LINE + " -- $prompt\n", encoding="utf-8")
    cmd = tmp_path / "agent.cmd"
    cmd.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(ecw, "resolve_agent_cmd", lambda env=None: (str(cmd), str(tmp_path)))
    assert ecw.repair_cursor_launcher_exe(launcher) == "rewritten"
    text = launcher.read_text(encoding="utf-8")
    assert "agent.exe" not in text.lower()
    assert "composer-2.5" in text
    assert "agent.cmd" in text.lower()


def test_fr13546_command_not_found_maps_launch_failed(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "The term 'agent.exe' is not recognized\n"
        "FullyQualifiedErrorId : CommandNotFoundException\n",
        encoding="utf-8",
    )
    assert (
        ecw.agent_exit_detail(1, [], log, tmp_path / "launch-cursor.ps1") == "launch_failed"
    )