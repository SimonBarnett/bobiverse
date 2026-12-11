"""FR #14320: ticket_closure reconcile closes idle_with_open_work monitor receipts."""
from __future__ import annotations

import idle_with_open_work_receipt as iwowr
import stall_filer as sf


def test_maybe_close_when_starve_gone():
    closed: list[int] = []

    def _close(_repo: str, num: int, comment: str):
        closed.append(num)
        assert sf.HEALED_IDLE_WITH_OPEN_COMMENT in comment

    issue = {
        "number": 14320,
        "state": "open",
        "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
        "body": "Fingerprint: idle_with_open_work",
    }
    out = iwowr.maybe_close_idle_with_open_work_receipt(
        issue,
        close_issue=_close,
        probe_starve=lambda: False,
    )
    assert out["action"] == "closed"
    assert closed == [14320]


def test_skip_close_while_starved():
    issue = {
        "number": 14320,
        "state": "open",
        "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
        "body": "Fingerprint: idle_with_open_work",
    }
    out = iwowr.maybe_close_idle_with_open_work_receipt(
        issue,
        close_issue=lambda *a, **k: None,
        probe_starve=lambda: True,
    )
    assert out["action"] == "skipped_still_starved"