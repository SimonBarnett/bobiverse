"""FR #11812: drop unused ShellRunner.cs after OperatorShell merge (#11801)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

IRC = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc"
SESSION = IRC / "IrcSession.cs"
SHELL_RUNNER = IRC / "ShellRunner.cs"


def test_fr11812_shell_runner_file_removed():
    assert not SHELL_RUNNER.is_file(), "ShellRunner.cs is orphan; use OperatorShell + OperatorShellJobQueue"


def test_fr11812_session_uses_operator_shell_queue():
    text = SESSION.read_text(encoding="utf-8")
    assert "OperatorShellJobQueue" in text
    assert "ShellRunner" not in text


def test_fr11812_no_shell_runner_type_in_airc_service_net():
    irc_dir = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc"
    hits: list[str] = []
    for path in irc_dir.rglob("*.cs"):
        if path.name == "ShellRunner.cs":
            hits.append(str(path.relative_to(ROOT)))
            continue
        body = path.read_text(encoding="utf-8")
        if "ShellRunner" in body:
            hits.append(f"{path.relative_to(ROOT)}")
    assert hits == []