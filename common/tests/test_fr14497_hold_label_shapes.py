# -*- coding: utf-8 -*-
"""FR #14497 / #14494: hold gates accept GitHub dict labels and plain string labels."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import gitclaim  # noqa: E402


def test_fr_hold_reason_dict_hold_label():
    assert gitclaim.fr_hold_reason(labels=[{"name": "hold"}]) == "hold label: hold"


def test_fr_hold_reason_string_hold_label():
    assert gitclaim.fr_hold_reason(labels="hold") == "hold label: hold"


def test_row_fr_hold_reason_string_labels_field():
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#1",
        "title": "held",
        "labels": "hold",
    }
    assert gitclaim.row_fr_hold_reason(row) == "hold label: hold"


def test_fr_hold_reason_dict_on_hold_label():
    assert gitclaim.fr_hold_reason(labels=[{"name": "on-hold"}]) == "hold label: on-hold"