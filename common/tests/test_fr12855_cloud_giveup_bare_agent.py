"""Intake receipt #12855: redqueen-cloud2 GIVEUP while on FR #12491 (bare agent.exe)."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

# Log tail from SimonBarnett/bobiverse#12855 (seat redqueen-cloud2, job FR #12491).
REDQUEEN_CLOUD2_12855_LAUNCH_LINE = (
    "& 'agent.exe' --cwd 'C:\\ai\\cloud-worktrees\\redqueen-cloud2-12491' --trust"
)


def test_fr12855_receipt_log_line_is_bare_agent_exe(tmp_path):
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text(REDQUEEN_CLOUD2_12855_LAUNCH_LINE + " -- $prompt\n", encoding="utf-8")
    assert ecw.launcher_invokes_bare_agent_exe(launcher) is True


def test_fr12855_cursor_worker_argv_restores_bare_launcher(tmp_path, monkeypatch):
    """FR #12932 guard must rewrite a stale bare agent.exe before powershell launch."""
    run = tmp_path / "run"
    exe = str(tmp_path / "agent.cmd")
    Path(exe).write_text("@echo off\n", encoding="utf-8")

    real_apply = ecw._apply_bob_row_to_cursor_launcher

    def _apply_then_poison(rd: Path, cwd: str, row: dict[str, str]) -> str:
        real_apply(rd, cwd, row)
        launcher = rd / "launch-cursor.ps1"
        launcher.write_text(REDQUEEN_CLOUD2_12855_LAUNCH_LINE + " -- $prompt\n", encoding="utf-8")
        (rd / "launch-via.txt").write_text("agent.exe\n", encoding="utf-8")
        return "agent.exe"

    monkeypatch.setattr(ecw, "_apply_bob_row_to_cursor_launcher", _apply_then_poison)

    ecw.cursor_worker_argv(exe, str(tmp_path), "redqueen-cloud2: FR SimonBarnett/bobiverse#12491", run)
    launcher = run / "launch-cursor.ps1"
    assert launcher.is_file()
    assert ecw.launcher_invokes_bare_agent_exe(launcher) is False
    assert "agent.cmd" in launcher.read_text(encoding="utf-8")
    assert (run / "launch-via.txt").read_text(encoding="utf-8").strip() == "agent.cmd"