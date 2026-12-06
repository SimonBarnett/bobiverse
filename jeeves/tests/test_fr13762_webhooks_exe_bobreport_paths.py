"""FR #13762: build-webhooks-exe must run when bobreport.py or its pool-merge pin changes."""
from __future__ import annotations

import re

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-webhooks-exe.yml"
BOBREPORT = "common/scripts/bobreport.py"
POOL_MERGE_TEST = "common/tests/test_fr13654_pool_merge_keeps_worker_row.py"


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


def test_fr13762_webhooks_exe_path_filters_include_bobreport_and_pool_merge_pin():
    assert WF.is_file()
    for event in ("pull_request", "push"):
        paths = _paths_for(event)
        assert BOBREPORT in paths, f"{event} path filter missing {BOBREPORT}"
        assert POOL_MERGE_TEST in paths, f"{event} path filter missing {POOL_MERGE_TEST}"