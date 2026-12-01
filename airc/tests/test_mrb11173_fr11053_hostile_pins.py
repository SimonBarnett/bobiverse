"""MRB #11173 hostile pins for FR #11053 (.NET IRC worker)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WORKER = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcConnectionWorker.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
HOST = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNetHost.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_mrb11173_worker_retries_without_stopping_service():
    text = _t(WORKER)
    assert "while (!_stopToken.IsCancellationRequested)" in text
    assert "Stop()" not in text
    assert "InfoException" in text


def test_mrb11173_join_log_only_after_server_join_echo():
    text = _t(SESSION)
    join_handler = text.split("if (string.Equals(msg.Command, \"JOIN\"", 1)[1].split("}", 1)[0]
    assert "InfoJoined" in join_handler
    assert "InfoJoinSent" not in join_handler


def test_mrb11173_sasl_authenticate_plus_chunking():
    text = _t(SESSION)
    assert '"AUTHENTICATE +"' in text or '"AUTHENTICATE " +' in text
    assert "chunkSize" in text


def test_mrb11173_onstart_wires_coordinator_disposes_on_stop():
    host = _t(HOST)
    assert "_irc = new IrcServiceCoordinator()" in host
    # FR #11257: OnStart SCM args are empty; IRC options come from process cmdline.
    assert "GetCommandLineArgs()" in host
    assert "_irc?.Dispose()" in host


def test_mrb11173_wonderland_probe_timeout_string():
    text = _t(SESSION)
    assert "chanserv-probe timeout -> wonderland" in text


def test_mrb11173_control_channel_reason_phrases():
    shop = _t(ROOT / "airc" / "dotnet" / "AircServiceNet" / "ShopSelector.cs")
    assert "registered-machine" in shop
    assert "wonderland-fallback" in shop