"""FR #13672: build-bob-ear.yml publishes the net8 BobEar host fleet ircBob runs."""
from __future__ import annotations

import re
from pathlib import Path

from ear_ci_source_paths import ear_ci_source_paths
from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"
NET_WF = ROOT / ".github" / "workflows" / "build-bob-ear-net.yml"
BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"

PLUGIN_DLLS = (
    "BobEar.Command.Seats.dll",
    "BobEar.Command.Help.dll",
    "BobEar.Seat.Cursor.dll",
    "BobEar.Seat.Copilot.dll",
    "BobEar.Contracts.dll",
)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _on_block(text: str) -> str:
    m = re.search(r"(?ms)^on:\n(.*?)(?=^permissions:|^jobs:)", text)
    assert m, "workflow missing on: block"
    return m.group(1)


def _event_block(on: str, event: str) -> str:
    m = re.search(
        rf"(?ms)^  {re.escape(event)}:\n(.*?)(?=^  [a-z_]+:|\Z)",
        on,
    )
    assert m, f"on: missing {event} block"
    return m.group(1)


def test_fr13672_main_ear_workflow_publishes_net8():
    text = _text(WF)
    assert "name: build-bob-ear" in text
    assert "setup-dotnet@v4" in text
    assert "8.0.x" in text
    assert "Build-BobEarNet.ps1" in text
    assert "Build-BobEar.ps1" not in text
    assert "pyinstaller" not in text.lower()
    assert "ear-net-publish" in text
    for dll in PLUGIN_DLLS:
        assert dll in text, f"workflow must gate {dll}"
    assert "workflow_commit=$($env:WORKFLOW_COMMIT)" in text
    assert "manifest.txt" in text
    assert "upload-artifact@v4" in text
    assert 'name: bob-ear' in text


def test_fr13672_provenance_records_plugin_dll_hashes():
    text = _text(WF)
    for key in (
        "bob_ear_command_seats_dll_sha256=",
        "bob_ear_command_help_dll_sha256=",
        "bob_ear_seat_cursor_dll_sha256=",
        "bob_ear_seat_copilot_dll_sha256=",
        "bob_ear_contracts_dll_sha256=",
    ):
        assert key in text, f"missing provenance key {key}"


def test_fr13672_path_filters_track_net_sources():
    text = _text(WF)
    on = _on_block(text)
    for event in ("pull_request", "push"):
        block = _event_block(on, event)
        for rel in ear_ci_source_paths():
            assert rel in block, f"{event} path filter missing {rel}"


def test_fr13672_folded_duplicate_net_workflow():
    assert not NET_WF.is_file(), "build-bob-ear-net.yml must fold into build-bob-ear.yml"
    assert BUILD.is_file()