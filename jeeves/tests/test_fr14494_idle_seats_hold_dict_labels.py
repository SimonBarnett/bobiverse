# -*- coding: utf-8 -*-
"""FR #14494: live /report rows with GitHub-shaped label dicts must not !assign hold/digest."""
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


def _row_14494_shape() -> dict:
    """Held fr-digest parent; labels as on public /bob/v1/report queue rows."""
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14494",
        "title": "Digest: idle_seats assigns held digests; chair_progress IndexError",
        "labels": [
            {"name": "feature-request"},
            {"name": "fr-digest"},
            {"name": "hold"},
        ],
        "body": "Kind: fr-digest\nDigest: true\n",
        "state": "open",
        "event": "issues",
    }


def _child_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14495",
        "title": "chair_progress IndexError: 3 on non-chair overlay",
        "labels": [{"name": "feature-request"}],
        "body": "Depends-on: #14494\n",
        "state": "open",
        "event": "issues",
    }


def test_fr14494_hold_dict_labels_blocked():
    row = _row_14494_shape()
    assert gitclaim.row_fr_skip_offer_reason(row)
    assert gitclaim.row_is_digest_gate(row)


def _row_hold_only_dict_shape() -> dict:
    """Non-digest FR with GitHub-shaped hold label (no hold body stamp)."""
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14999",
        "title": "held product tweak",
        "labels": [{"name": "feature-request"}, {"name": "hold"}],
        "body": "Ordinary FR body.\n",
        "state": "open",
        "event": "issues",
    }


def _row_unheld_control() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#15000",
        "title": "same shape without hold",
        "labels": [{"name": "feature-request"}],
        "body": "Ordinary FR body.\n",
        "state": "open",
        "event": "issues",
    }


def test_fr14494_hold_dict_without_digest_gate():
    """Hold gate must not rely on fr-digest rejection (CodeRabbit MRB #14497)."""
    idle = [{"machine": "marchhare", "nick": "marchhare-cursor1", "state": "idle"}]
    held = _row_hold_only_dict_shape()
    clear = _row_unheld_control()
    assert gitclaim.row_fr_hold_reason(held) == "hold label: hold"
    assert gitclaim.row_fr_hold_reason(clear) is None
    assert ia.intervene_blocked_fr_row(held)
    assert not idle_seats.row_offerable_from_report_fields(held, "marchhare-cursor1", idle)
    assert idle_seats.row_offerable_from_report_fields(clear, "marchhare-cursor1", idle)
    report = {"idle_seats": idle, "unaccepted": [held, clear]}
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    planned = ia.plan_assigns(idle, report["unaccepted"], offerable_fn=fn, max_assigns=4)
    nums = {p["id"] for p in planned}
    assert "14999" not in nums
    assert "15000" in nums


def test_fr14494_intervene_skips_held_digest_dict_labels():
    idle = [{"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"}]
    digest = _row_14494_shape()
    assert ia.intervene_blocked_fr_row(digest)
    assert not idle_seats.row_offerable_from_report_fields(digest, "flamingo-cursor2", idle)
    report = {"idle_seats": idle, "unaccepted": [digest, _child_row()]}
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    planned = ia.plan_assigns(idle, report["unaccepted"], offerable_fn=fn, max_assigns=4)
    nums = {p["id"] for p in planned}
    assert "14494" not in nums
    assert "14495" in nums