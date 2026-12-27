"""FR #14915: cloud ear GIVEUP on machine-mismatched FR assign before ACK."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw

_ISSUE_14842 = {
    "title": "FR: walrus Jeeves disk_starvation still missing merged 14840 FreeGB probe",
    "body": (
        "Depends-on: #14841\nneeds-walrus\nrequire_machine: walrus\n"
        "Fix: sync/install the merged monitor script onto walrus Jeeves.\n"
    ),
    "state": "open",
    "labels": [
        {"name": "feature-request"},
        {"name": "needs-walrus"},
    ],
}


def test_fr14915_cloud_intake_class_for_require_machine_giveup():
    line = (
        "GIVEUP FR SimonBarnett/bobiverse#14842 reason=require_machine=walrus"
    )
    assert ecw.cloud_intake_why("GIVEUP", line) == "require_machine=walrus"


def test_fr14915_gate_uses_live_issue_labels_not_queue_stamp():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=_ISSUE_14842):
        assert (
            ecw.fr_assign_require_machine_gate_reason(
                "SimonBarnett/bobiverse",
                "14842",
                "flamingo-cursor2",
                token="tok",
            )
            == "require_machine=walrus"
        )