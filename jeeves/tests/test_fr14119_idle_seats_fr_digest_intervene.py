# -*- coding: utf-8 -*-
"""FR #14119: idle_seats intervene must never !assign unheld fr-digest parents (#14062)."""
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


def _digest_14062_row() -> dict:
    """Live #14062: unheld fr-digest parent (no hold label)."""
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


def _mrb_open_row() -> dict:
    return {
        "repo": REPO,
        "task": "MRB",
        "id": "#14068",
        "title": "MRB example",
        "labels": ["feature-request"],
        "state": "open",
    }


def test_fr14119_plan_assigns_skips_fr_digest_even_without_offerable_fn():
    """Regression: offerable_fn=None must not ear-assign digest parent #14062."""
    idle = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]
    digest = _digest_14062_row()
    assert gitclaim.row_is_digest_gate(digest)
    planned = ia.plan_assigns(idle, [digest, _mrb_open_row()], offerable_fn=None, max_assigns=4)
    nums = {p["id"] for p in planned}
    assert "14062" not in nums
    assert "14068" in nums


def test_fr14119_intervene_blocked_fr_row_matches_idle_seats_gate():
    digest = _digest_14062_row()
    assert ia.intervene_blocked_fr_row(digest)
    idle = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]
    assert not idle_seats.row_offerable_from_report_fields(digest, "redqueen-cursor2", idle)


def test_fr14119_plan_assigns_source_wires_intervene_blocked_fr_row():
    src = Path(__file__).resolve().parents[1] / "tools" / "monitor" / "intervene_assign.py"
    text = src.read_text(encoding="utf-8")
    start = text.index("def plan_assigns")
    end = text.find("\ndef ", start + 1)
    chunk = text[start:end] if end != -1 else text[start:]
    assert "intervene_blocked_fr_row" in chunk
    assert "FR #14119" in text