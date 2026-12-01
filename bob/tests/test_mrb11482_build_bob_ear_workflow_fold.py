"""MRB #11482: apply FR #11434 build-bob-ear handoff; handoff doc removed."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

EAR_WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"
HANDOFF = ROOT / "bob" / "docs" / "fr-11434-build-bob-ear-workflow-handoff.yml"

COPILOT_PATHS = (
    "bob/tests/test_fr11369_ear_copilot_seat_mcp.py",
    "bob/tests/test_fr11370_ear_copilot_seat_dispatch.py",
    "common/scripts/ear_copilot_seat.py",
    "common/scripts/ear_copilot_workers.py",
)


def _on_block(text: str) -> str:
    m = re.search(r"(?ms)^on:\n(.*?)(?=^permissions:|^jobs:)", text)
    assert m, "workflow missing on: block"
    return m.group(1)


def _path_set(on: str, event: str) -> set[str]:
    m = re.search(
        rf"(?ms)^  {re.escape(event)}:\n(.*?)(?=^  [a-z_]+:|\Z)",
        on,
    )
    assert m, f"on: missing {event} block"
    return set(re.findall(r"^      - (.+)$", m.group(1), re.M))


def test_mrb11482_handoff_doc_removed():
    assert not HANDOFF.is_file(), "fr-11434 handoff must be deleted after workflow fold"


def test_mrb11482_pr_push_path_filters_match():
    text = EAR_WF.read_text(encoding="utf-8")
    on = _on_block(text)
    pr_paths = _path_set(on, "pull_request")
    push_paths = _path_set(on, "push")
    assert pr_paths == push_paths, "pull_request and push path filters must match"
    for rel in COPILOT_PATHS:
        assert rel in pr_paths, f"missing {rel}"