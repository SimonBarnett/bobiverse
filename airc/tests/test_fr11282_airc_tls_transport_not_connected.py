"""FR #11282: do not log InvalidOperationException when transport probe write races disconnect."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

TLS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcTlsTransport.cs"
WSS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcWssTransport.cs"
WORKER = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcConnectionWorker.cs"
TESTS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.Tests" / "IrcTransportNotConnectedTests.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11282_tls_gate_connected_before_write():
    text = _t(TLS)
    assert "volatile bool _connected" in text
    assert "_connected = true" in text
    assert "Task.CompletedTask" in text.split("WriteLineAsync")[1]


def test_fr11282_wss_open_check_after_connect():
    text = _t(WSS)
    assert "WebSocketState.Open" in text
    assert "wss socket not open after connect" in text


def test_fr11282_worker_benign_not_connected_filter():
    text = _t(WORKER)
    assert "IsBenignTransportCandidateFailure" in text
    assert '"not connected"' in text


def test_fr11282_unit_tests_present():
    text = _t(TESTS)
    assert "Tls_write_before_connect_is_silent_not_exception" in text
    assert "Connection_worker_suppresses_not_connected_probe_log" in text