# -*- coding: utf-8 -*-
"""FR #14507: park-only dispatch labels as GitHub dicts."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")

PARK_BODY = "Do not bob-job until human dispatch.\nPark: park-only (no bob-job-loop)\n"


def test_dict_dispatch_label_clears_park_only():
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "14507",
        "title": "BOB-10",
        "body": PARK_BODY,
        "labels": [{"name": "dispatched", "color": "ededed"}],
    }
    assert gitclaim.row_fr_park_only_reason(row) is None
    assert gitclaim.fr_park_only_reason(
        title="BOB-10",
        body=PARK_BODY,
        labels=[{"name": "human-dispatch"}],
    ) is None


def test_dict_labels_without_dispatch_still_park():
    row = {
        "task": "FR",
        "title": "BOB-10",
        "body": PARK_BODY,
        "labels": [{"name": "feature-request"}],
    }
    reason = gitclaim.row_fr_park_only_reason(row)
    assert reason
    assert "park-only" in reason.lower() or "bob-job" in reason.lower()
