"""FR #14060: ticket_closure closes GIVEUP receipts on issues reopened webhook."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
if str(MONITOR) not in sys.path:
    sys.path.insert(0, str(MONITOR))

import ticket_closure as tc  # noqa: E402

TITLE_13933 = (
    "GIVEUP MRB SimonBarnett/priority-mcp#1031 stdout_stopped nick=redqueen-cursor2"
)


def test_ingest_reopen_webhook_closes_ear_cloud_giveup_receipt(monkeypatch):
    closed: list[int] = []

    def fake_close(repo: str, number: int, comment: str) -> None:
        closed.append(int(number))

    import fr_digest_auto_close as fac

    monkeypatch.setattr(fac, "default_close_issue", fake_close)

    payload = {
        "action": "reopened",
        "issue": {
            "number": 13933,
            "state": "open",
            "title": TITLE_13933,
            "body": "Seat x gave up MRB SimonBarnett/priority-mcp#1031 because stdout_stopped.",
            "labels": [{"name": "via-intake"}],
        },
        "repository": {"full_name": "SimonBarnett/bobiverse"},
    }
    out = tc.ingest_github_issue_reopen_webhook(Path("."), "issues", payload)
    assert out.get("accepted") is True
    assert closed == [13933]