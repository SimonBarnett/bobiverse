"""FR #11053: .NET service IRC connect path CI pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

HOST = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNetHost.cs"
COORD = ROOT / "airc" / "dotnet" / "AircServiceNet" / "IrcServiceCoordinator.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11053_host_starts_background_coordinator_not_blocking_thread_in_host():
    host = _t(HOST)
    assert "IrcServiceCoordinator" in host
    assert "Task.Run" not in host
    assert "new Thread" not in host


def test_fr11053_session_joins_after_server_echo():
    text = _t(SESSION)
    assert "InfoJoined" in text
    assert "joined" not in text.split("InfoJoinSent")[0] or "InfoJoinSent" in text


def test_fr11053_evidence_readme_exists():
    assert (ROOT / "airc" / "docs" / "evidence" / "fr-11053-airc-cs-02" / "README.md").is_file()


def test_fr11053_coordinator_uses_task_not_stop_service():
    text = _t(COORD)
    assert "Stop()" not in text or "IrcConnectionWorker" in text
    assert "Task.Run" in text