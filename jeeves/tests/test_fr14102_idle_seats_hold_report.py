# -*- coding: utf-8 -*-
"""FR #14102: live-report idle_seats must not treat label:hold rows as offerable."""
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


def _held_digest_row() -> dict:
    """Class of #14074: fr-digest parent still carries hold while gates are open."""
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14074",
        "title": "Digest: non-chair monitor checks false-FAIL",
        "labels": ["feature-request", "via-intake", "hold", "fr-digest"],
        "body": "Depends-on: (none)\n\nKind: fr-digest\n",
        "state": "open",
        "event": "issues",
    }


def _held_product_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14102",
        "title": "held product FR",
        "labels": ["feature-request", "hold"],
        "body": "Acceptance: implement gate.\n",
        "state": "open",
        "event": "issues",
    }


def _open_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": "#14103",
        "title": "normal child FR",
        "labels": ["feature-request"],
        "body": "Depends-on: (none)\n",
        "state": "open",
        "event": "issues",
    }


def test_fr14102_report_fields_reject_hold_label():
    held = _held_product_row()
    idle = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]
    assert gitclaim.row_fr_skip_offer_reason(held)
    assert not idle_seats.row_offerable_from_report_fields(held, "redqueen-cursor2", idle)


def test_fr14102_report_fields_reject_held_fr_digest_parent():
    row = _held_digest_row()
    idle = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]
    assert gitclaim.row_is_digest_gate(row)
    assert not idle_seats.row_offerable_from_report_fields(row, "redqueen-cursor2", idle)


def test_fr14102_live_report_estimate_excludes_held_rows():
    idle = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]
    rows = [_held_digest_row(), _held_product_row(), _open_row()]
    n = idle_seats.estimate_offerable_from_report(rows, idle, now=1_700_000_000.0)
    assert n == 1


def test_fr14102_intervene_skips_held_rows_from_live_report():
    report = {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}],
        "unaccepted": [_held_digest_row(), _held_product_row(), _open_row()],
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
    assert nums == {"14103"}


def test_fr14102_row_offerable_from_report_fields_wires_hold_gate():
    src_path = Path(__file__).resolve().parents[1] / "tools" / "monitor" / "idle_seats.py"
    src = src_path.read_text(encoding="utf-8")
    start = src.index("def row_offerable_from_report_fields")
    end = src.find("\ndef ", start + 1)
    chunk = src[start:end] if end != -1 else src[start:]
    assert "_fr_row_blocked_for_monitor_offer" in chunk
    helper_start = src.index("def _fr_row_blocked_for_monitor_offer")
    helper_end = src.find("\ndef ", helper_start + 1)
    helper = src[helper_start:helper_end] if helper_end != -1 else src[helper_start:]
    assert "row_fr_skip_offer_reason" in helper