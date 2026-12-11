"""FR #13880: install_provenance_lag ops intakes need human/elevated host install."""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw
import gitclaim as gc

ISSUE_12193 = {
    "title": "bob install on marchhare is 148 commits behind tip",
    "body": (
        "## What\ninstall_provenance_lag EXIT 1. bob on marchhare is behind origin/main.\n"
        "## Where\nCheck install_provenance_lag (FR #10551). Machine marchhare.\n"
        "## Fix\nFleet install/update of bob on marchhare to tip once the install gate allows. "
        "Do not install from this non-chair monitor.\n"
    ),
    "state": "open",
    "labels": [{"name": "via-intake"}, {"name": "feature-request"}],
}

ISSUE_13880 = {
    "title": "FR #12193 cloud seat cannot run elevated tip catchup",
    "body": (
        "what: marchhare-cursor1 FR #12193 live Install-FlamingoBobTipCatchUp -Install fails\n"
        "fix: offer #12193 to needs-human ops or run catchup from elevated console\n"
    ),
    "state": "open",
    "labels": [{"name": "via-intake"}, {"name": "feature-request"}],
}


def test_issue_12193_is_elevated_fleet_install_ops():
    assert gc.issue_elevated_fleet_install_ops_reason(
        title=ISSUE_12193["title"],
        body=ISSUE_12193["body"],
        labels=[x["name"] for x in ISSUE_12193["labels"]],
    ) == "elevated_fleet_install_ops"


def test_issue_14131_chair_template_non_target_cloud_seat_is_ops_gate():
    assert gc.issue_elevated_fleet_install_ops_reason(
        title="install lag receipt",
        body=(
            "<!-- bob_fr14056_install_provenance_lag_chair -->\n"
            "install_provenance_lag EXIT 1. jeeves on marchhare.\n"
            "Do not install from a non-target cloud seat.\n"
        ),
        labels=["via-intake"],
    ) == "elevated_fleet_install_ops"


def test_issue_13880_implement_fr_not_ops_gate():
    assert (
        gc.issue_elevated_fleet_install_ops_reason(
            title=ISSUE_13880["title"],
            body=ISSUE_13880["body"],
            labels=[x["name"] for x in ISSUE_13880["labels"]],
        )
        is None
    )


def test_stamp_needs_human_on_enqueue():
    row = {
        "task": "FR",
        "title": ISSUE_12193["title"],
        "body": ISSUE_12193["body"],
        "labels": ["via-intake"],
    }
    gc._stamp_elevated_fleet_install_needs_human(row)
    assert row.get("needs_human") is True


def test_stamp_require_machine_bobiverse_enqueue_stamps_needs_human():
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#12193",
        "title": ISSUE_12193["title"],
        "body": ISSUE_12193["body"],
        "labels": [x["name"] for x in ISSUE_12193["labels"]],
    }
    gc._stamp_require_machine(row, None)
    assert row.get("needs_human") is True


def test_elevated_fleet_install_giveup_line():
    line = ecw.fr_assign_elevated_fleet_install_giveup_line(
        "FR", "SimonBarnett/bobiverse", "12193"
    )
    assert line == (
        "GIVEUP FR SimonBarnett/bobiverse#12193 reason=elevated_fleet_install_ops"
    )
    assert ecw.cloud_intake_why("GIVEUP", line) == "elevated_fleet_install_ops"


def test_fr_assign_elevated_fleet_install_gate_matches_chair():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=ISSUE_12193):
        why = ecw.fr_assign_elevated_fleet_install_gate_reason(
            "SimonBarnett/bobiverse", "12193", token="t"
        )
    assert why == "elevated_fleet_install_ops"


def test_fr13880_run_one_seat_ops_gate_before_ack():
    text = inspect.getsource(ecw.run_one_seat)
    ops = text.index("fr_assign_elevated_fleet_install_gate_reason(")
    ack = text.index("_receipt(ack_wire, ")
    assert ops < ack


def test_elevated_fleet_install_posts_intake_class(tmp_path):
    sent: dict[str, object] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = json.loads(request.data.decode())
        return _Resp()

    detail = "GIVEUP FR SimonBarnett/bobiverse#12193 reason=elevated_fleet_install_ops"
    ecw.report_agent_error(
        nick="marchhare-cursor1",
        job="SimonBarnett/bobiverse#12193",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat marchhare-cursor1 elevated_fleet_install_ops"