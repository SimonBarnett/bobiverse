"""MRB #11417: ear copilot supervisor must wire at IRC 001 and rebuild bob-ear."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

IRC = ROOT / "common" / "scripts" / "irc_agent.py"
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


def test_mrb11417_ear_copilot_workers_in_build_bob_ear_paths():
    text = EAR_WF.read_text(encoding="utf-8")
    on = _on_block(text)
    for event in ("pull_request", "push"):
        paths = _event_block(on, event)
        assert SEATS_GLOB in paths, f"build-bob-ear {event} path filter missing {SEATS_GLOB}"


def test_mrb11417_irc_agent_001_starts_copilot_watch():
    body = IRC.read_text(encoding="utf-8")
    m = re.search(
        r'if cmd == "001":.*?ear_copilot_workers\.start_watch_from_ear',
        body,
        re.S,
    )
    assert m, "irc_agent 001 handler must call ear_copilot_workers.start_watch_from_ear"