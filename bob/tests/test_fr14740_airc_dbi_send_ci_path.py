"""FR #14740: pytest-airc-priority path filters must include Priority DBI send gates.

PR #14739 adds bob/tests/test_airc_dbi_send.py static gates for airc/priority-dbi.
Merges that only touch those files must run the pytest job (see FR #14732).
"""

from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "pytest-airc-priority.yml"
PATH_PINS = (
    "airc/priority-dbi/**",
    "airc/scripts/Install-AircPriorityDbiSend.ps1",
    "bob/docs/airc-priority-send.txt",
    "bob/tests/test_airc_dbi_send.py",
)


def _on_block(text: str) -> str:
    m = re.search(r"(?ms)^on:\n(.*?)(?=^jobs:)", text)
    assert m, "workflow missing on: block"
    return m.group(1)


def _event_block(on: str, event: str) -> str:
    m = re.search(
        rf"(?ms)^  {re.escape(event)}:\n(.*?)(?=^  [a-z_]+:|\Z)",
        on,
    )
    assert m, f"on: missing {event} block"
    return m.group(1)


def test_fr14740_airc_dbi_send_paths_in_pull_request_and_push():
    text = WF.read_text(encoding="utf-8")
    on = _on_block(text)
    for event in ("pull_request", "push"):
        paths = _event_block(on, event)
        for pin in PATH_PINS:
            assert pin in paths, f"pytest-airc-priority {event} path filter missing {pin}"


def test_fr14740_airc_dbi_send_pytest_invoked_in_job():
    text = WF.read_text(encoding="utf-8")
    assert "bob/tests/test_airc_dbi_send.py" in text
    assert "python -m pytest" in text