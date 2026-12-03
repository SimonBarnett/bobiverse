"""FR #12503 / #11974: Grok row must not break Cursor models; resolve agent.exe from interactive home."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw


def test_grok_cli_with_composer_model_keeps_cursor_launcher(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("& 'agent.cmd' --trust\n", encoding="utf-8")
    row = {"cli": "Grok Build", "model": "composer-2.5", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.cmd"
    assert (rd / "launch-via.txt").read_text(encoding="utf-8").strip() == "agent.cmd"
    assert launcher.read_text(encoding="utf-8") == "& 'agent.cmd' --trust\n"


def test_grok_row_uses_interactive_profile_agent_exe(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("& 'agent.cmd' --trust\n", encoding="utf-8")
    interactive = tmp_path / "Users" / "Operator"
    agent = interactive / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    system = tmp_path / "system32"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))

    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: interactive)

    row = {"cli": "grok", "model": "grok-4", "context": "256", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.exe"
    text = launcher.read_text(encoding="utf-8")
    assert str(agent).replace("\\", "\\\\") in text or str(agent) in text
    assert "agent.cmd" not in text.split("\n")[0]


def test_grok_row_without_agent_exe_keeps_cursor_launcher(tmp_path, monkeypatch):
    rd = tmp_path / "run"
    rd.mkdir()
    launcher = rd / "launch-cursor.ps1"
    launcher.write_text("& 'agent.cmd' --trust\n", encoding="utf-8")
    system = tmp_path / "system32"
    system.mkdir()
    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))
    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: None)
    row = {"cli": "Grok Build", "model": "grok-4", "context": "", "effort": "high"}
    via = ecw._apply_bob_row_to_cursor_launcher(rd, str(tmp_path / "wt"), row)
    assert via == "agent.cmd"
    assert launcher.read_text(encoding="utf-8") == "& 'agent.cmd' --trust\n"


def test_resolve_grok_agent_prefers_interactive_when_system_profile_missing(tmp_path, monkeypatch):
    system = tmp_path / "system32"
    system.mkdir()
    interactive = tmp_path / "Users" / "Operator"
    agent = interactive / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")

    monkeypatch.setitem(ecw.os.environ, "USERPROFILE", str(system))

    def _ihome():
        return interactive

    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", _ihome)
    got = ecw._resolve_grok_agent_exe()
    assert got == agent