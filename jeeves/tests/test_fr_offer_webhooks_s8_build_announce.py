"""FR #12400: builds are announced only as START, PASS, or FAIL."""
from __future__ import annotations

import offer_webhooks


def test_build_lines_are_start_pass_fail_only():
    start = {"action": "requested", "workflow_run": {"name": "build-jeeves", "status": "queued"}}
    ok = {"action": "completed", "workflow_run": {"name": "build-jeeves", "status": "completed", "conclusion": "success"}}
    bad = {"action": "completed", "workflow_run": {"name": "build-jeeves", "status": "completed", "conclusion": "failure"}}
    other = {"action": "opened", "pull_request": {"number": 1}}
    assert offer_webhooks.format_build_line(start) == "Build build-jeeves START"
    assert offer_webhooks.format_build_line(ok) == "Build build-jeeves PASS"
    assert offer_webhooks.format_build_line(bad) == "Build build-jeeves FAIL"
    assert offer_webhooks.format_build_line(other) == ""
