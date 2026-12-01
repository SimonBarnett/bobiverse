"""FR #10707: build-bob-ear path filters must include ear_cloud_workers.py.

PyInstaller loads it from the irc_agent ear startup path; merges that only
touch this module must rebuild bob-ear.exe (see PR #10700 / workflow_dispatch).
"""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

EAR_WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"
ECW = "common/scripts/ear_cloud_workers.py"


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
        assert ECW in paths, f"build-bob-ear {event} path filter missing {ECW}"