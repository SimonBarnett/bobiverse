"""FR #10707 / #13672: build-bob-ear path filters must rebuild cloud seat sources.

Fleet ircBob runs the net8 publish; cursor/cloud seat code lives under
bob/dotnet/seats/cursor (PyInstaller ear_cloud_workers.py is legacy-only).
"""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

EAR_WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"
SEATS_GLOB = "bob/dotnet/seats/**"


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


def test_fr10707_ear_cloud_workers_in_pull_request_and_push_paths():
    text = EAR_WF.read_text(encoding="utf-8")
    on = _on_block(text)
    for event in ("pull_request", "push"):
        paths = _event_block(on, event)
        assert SEATS_GLOB in paths, f"build-bob-ear {event} path filter missing {SEATS_GLOB}"