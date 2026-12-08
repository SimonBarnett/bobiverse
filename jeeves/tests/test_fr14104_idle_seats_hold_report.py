# -*- coding: utf-8 -*-
"""FR #14104: monitor intervene must refuse rows with GitHub label hold."""
from __future__ import annotations

import sys
import time
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import gitclaim  # noqa: E402
import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402

REPO = "SimonBarnett/bobiverse"


def _held_digest_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14074",
        "title": "Digest: bobiverse harvest WP",
        "labels": ["feature-request", "fr-digest", "hold"],
        "body": "Depends-on: (none)\n\nKind: fr-digest\n",
        "state": "open",
        "event": "issues",
    }


def _held_product_fr() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14099",
        "title": "FR: example held product ticket",
        "labels": ["feature-request", "hold"],
        "body": "Implement while gates open.\n",
        "state": "open",
        "event": "issues",
    }


def _open_child_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14075",
        "title": "Child of held digest",
        "labels": ["feature-request"],
        "body": "Depends-on: #14074\n\nChild work.\n",
        "state": "open",
        "event": "issues",
    }


def test_fr14104_report_fields_reject_hold_labeled_rows():
    idle = [{"machine": "marchhare", "nick": "marchhare-cursor1", "state": "idle"}]
    held_digest = _held_digest_row()
    held_fr = _held_product_fr()
    assert gitclaim.row_fr_skip_offer_reason(held_digest)
    assert gitclaim.row_fr_skip_offer_reason(held_fr)
    assert not idle_seats.row_offerable_from_report_fields(
        held_digest, "marchhare-cursor1", idle
    )
    assert not idle_seats.row_offerable_from_report_fields(
        held_fr, "marchhare-cursor1", idle
    )


def test_fr14104_intervene_skips_held_digest_parent():
    report = {
        "source": "live_report",
        "idle_seats": [
            {"machine": "marchhare", "nick": "marchhare-cursor1", "state": "idle"},
        ],
        "unaccepted": [_held_digest_row(), _open_child_row()],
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
    assert "14074" not in nums
    assert "14075" in nums


def test_fr14104_row_offerable_to_nick_mirrors_hold_gate():
    gc = gitclaim
    row = _held_product_fr()
    doc = {"v": 1, "unaccepted": [row], "accepted": [], "done": []}
    now = time.time()
    assert not idle_seats._row_offerable_to_nick(
        gc, doc, {}, set(), row, "marchhare-cursor1", now, None
    )


def test_fr14104_row_offerable_from_report_fields_wires_hold_gate():
    src_path = Path(__file__).resolve().parents[1] / "tools" / "monitor" / "idle_seats.py"
    src = src_path.read_text(encoding="utf-8")
    assert "row_fr_skip_offer_reason" in src
    assert "FR #14104" in src
    start = src.index("def _fr_row_blocked_for_monitor_offer")
    end = src.find("\ndef ", start + 1)
    chunk = src[start:end] if end != -1 else src[start:]
    assert "row_fr_skip_offer_reason" in chunk