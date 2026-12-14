"""FR #14685: main push of gitjobs scripts must rebuild webhooks.exe.

build-webhooks-exe pull_request paths already include gitjobs_store/http/conn;
push to main must match so merged script fixes publish webhooks.exe.
"""
from __future__ import annotations

import re

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-webhooks-exe.yml"

GITJOBS_PATHS = (
    "common/scripts/gitjobs_store.py",
    "common/scripts/gitjobs_http.py",
    "common/scripts/gitjobs_conn.py",
)
FREEZE_REQ = "common/requirements-freeze.txt"


def _on_block(text: str) -> str:
    m = re.search(r"(?ms)^on:\n(.*?)(?=^concurrency:|^permissions:|^jobs:)", text)
    assert m, "workflow missing on: block"
    return m.group(1)


def _event_block(on: str, event: str) -> str:
    m = re.search(
        rf"(?ms)^  {re.escape(event)}:\n(.*?)(?=^  [a-z_]+:|\Z)",
        on,
    )
    assert m, f"on: missing {event} block"
    return m.group(1)


def _paths_for(event: str) -> str:
    on = _on_block(WF.read_text(encoding="utf-8"))
    block = _event_block(on, event)
    return block.split("paths:", 1)[1]


def test_fr14685_push_path_filters_include_gitjobs_modules():
    assert WF.is_file()
    for event in ("pull_request", "push"):
        paths = _paths_for(event)
        for rel in GITJOBS_PATHS:
            assert rel in paths, f"{event} path filter missing {rel}"


def test_fr14685_push_path_filters_match_pr_for_freeze_deps():
    """Freeze requirements changes must rebuild on main the same as on PR."""
    pr_paths = _paths_for("pull_request")
    push_paths = _paths_for("push")
    assert FREEZE_REQ in pr_paths
    assert FREEZE_REQ in push_paths, "push path filter missing requirements-freeze.txt"