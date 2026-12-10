"""FR #14260: stable fingerprint/dedupe + receipt auto-close for non-chair queue_flow."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import _common as common  # noqa: E402
import queue_flow  # noqa: E402


def _args(chair: Path, digest: Path):
    return SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)


def test_fr14260_missing_queue_stale_report_emits_stable_dedupe_key(tmp_path, monkeypatch):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: None)

    payload, code = queue_flow.check(_args(chair, digest))
    assert code == common.EXIT_FINDING
    fp = queue_flow.MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP
    assert payload.get("fingerprint") == fp
    assert payload.get("dedupe_key") == hashlib.sha256(fp.encode()).hexdigest()[:32]
    assert any("live report unavailable" in f for f in payload.get("findings") or [])


def test_fr14260_receipt_matcher_and_close_when_live_fresh():
    import queue_flow_missing_queue_receipt as mod

    issue = {
        "number": 14260,
        "state": "open",
        "title": "monitor queue_flow: queue.json missing at C:\\Users\\simon\\.jeeves",
        "body": "Check queue_flow. queue.json missing\nFR #14260",
    }
    assert mod._is_queue_flow_missing_queue_receipt(issue) is True
    closed: list[tuple[str, int, str]] = []

    def _close(repo: str, num: int, comment: str) -> None:
        closed.append((repo, num, comment))

    out = mod.maybe_close_queue_flow_missing_queue_receipt(
        issue,
        close_issue=_close,
        probe_fresh=lambda: True,
    )
    assert out["action"] == "closed"
    assert closed == [(mod.RECEIPT_REPO, 14260, mod.CLOSE_COMMENT)]

    stale = mod.maybe_close_queue_flow_missing_queue_receipt(
        issue,
        close_issue=_close,
        probe_fresh=lambda: False,
    )
    assert stale["action"] == "skipped_still_stale"