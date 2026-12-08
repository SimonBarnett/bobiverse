# -*- coding: utf-8 -*-
"""FR #14095: live-report idle_seats intervene must not !assign fr-digest parents."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import gitclaim  # noqa: E402
import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402

REPO = "SimonBarnett/bobiverse"


def _digest_parent_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14062",
        "title": "Digest: bob.ntsa.uk front door",
        "labels": ["feature-request", "fr-digest"],
        "body": "Depends-on: (none)\n\nKind: fr-digest\n",
        "state": "open",
        "event": "issues",
    }


def _child_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14063",
        "title": "Downloads page: Jeeves Agent card",
        "labels": ["feature-request"],
        "body": "Depends-on: #14062\n\nImplement downloads.\n",
        "state": "open",
        "event": "issues",
    }


def test_fr14095_report_fields_reject_labeled_fr_digest_parent():
    row = _digest_parent_row()
    idle = [{"machine": "marchhare", "nick": "marchhare-cursor2", "state": "idle"}]
    assert gitclaim.row_is_digest_gate(row)
    assert not idle_seats.row_offerable_from_report_fields(row, "marchhare-cursor2", idle)


def test_fr14095_report_fields_offer_child_not_digest_parent():
    digest = _digest_parent_row()
    child = _child_row()
    idle = [{"machine": "marchhare", "nick": "marchhare-cursor2", "state": "idle"}]
    assert idle_seats.row_offerable_from_report_fields(child, "marchhare-cursor2", idle)
    assert not idle_seats.row_offerable_from_report_fields(digest, "marchhare-cursor2", idle)


def test_fr14095_intervene_plans_child_only_from_live_report(tmp_path):
    report = {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [
            {"machine": "marchhare", "nick": "marchhare-cursor2", "state": "idle"},
        ],
        "unaccepted": [_digest_parent_row(), _child_row()],
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    planned = ia.plan_assigns(
        report["idle_seats"],
        report["unaccepted"],
        offerable_fn=fn,
        max_assigns=4,
    )
    nums = {p["id"] for p in planned}
    assert "14062" not in nums
    assert "14063" in nums


def test_fr14095_row_offerable_from_report_fields_wires_gitclaim_fr_gates():
    """Hostile: FR gates must live inside row_offerable_from_report_fields (not only intervene)."""
    src_path = Path(__file__).resolve().parents[1] / "tools" / "monitor" / "idle_seats.py"
    src = src_path.read_text(encoding="utf-8")
    start = src.index("def row_offerable_from_report_fields")
    end = src.find("\ndef ", start + 1)
    chunk = src[start:end] if end != -1 else src[start:]
    assert "row_is_digest_gate" in chunk or "_fr_row_blocked_for_monitor_offer" in chunk
    assert "row_skip_fr_reason" in chunk or "_fr_row_blocked_for_monitor_offer" in chunk
    assert "FR #14095" in chunk or "FR #14104" in chunk