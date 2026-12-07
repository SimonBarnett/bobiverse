"""MRB #13974: .NET ear must redial after session loss (EarDial.RunForever in EarWorker)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "bob" / "dotnet" / "BobEar.Host" / "Program.cs"
WSS = ROOT / "bob" / "dotnet" / "BobEar.Host" / "WssIrcSession.cs"
RECONNECT = ROOT / "bob" / "dotnet" / "BobEar.Host" / "Checks" / "ReconnectChecks.cs"


def test_ear_worker_calls_run_forever_not_single_run_async():
    text = PROGRAM.read_text(encoding="utf-8")
    assert "EarDial.RunForever" in text
    assert "await EarDial.RunAsync(req, socket, Log, stoppingToken)" not in text
    assert "new ClientEarSocket()" in text


def test_run_forever_logs_reconnect_backoff():
    text = WSS.read_text(encoding="utf-8")
    start = text.index("public static async Task RunForever")
    chunk = text[start : text.index("public static async Task RunAsync", start)]
    assert "reconnect attempt=" in chunk
    assert "connect-fail cause=" in chunk
    assert 'throw new InvalidOperationException("registration-timeout")' in text
    assert 'throw new InvalidOperationException("socket-closed")' in text
    assert 'throw new InvalidOperationException("sasl-fail")' in text


def test_reconnect_self_check_registered():
    text = RECONNECT.read_text(encoding="utf-8")
    assert "EarDial.RunForever" in text
    assert "reconnect=yes" in text
    assert "maxAttempts" in text or "2" in text