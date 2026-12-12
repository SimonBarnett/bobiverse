"""FR #14400: repeat offer-gap — #14131 must stay off flamingo-cursor2 cloud seats."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402
import idle_seats  # noqa: E402

_ISSUE_14400_BODY = (
    "What: Chair offered FR #14131 (install_provenance_lag jeeves on marchhare, body "
    "require_machine: marchhare) to flamingo-cursor2. Where: gitclaim offer / queue. "
    "Evidence: seat=flamingo-cursor2; issue Fix says do not install from non-target cloud seat; "
    "prior offer-gap #14132 (flamingo). Fix: route #14131 to marchhare shop only; keep row "
    "machine-pinned per FR #14252."
)

_ISSUE_14131_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## Fix\n"
    "Do not install from a non-target cloud seat.\n"
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_FLAMINGO = [{"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"}]


def test_fr14400_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14400") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14400_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: FR #14131 marchhare install offered to flamingo-cursor2",
            body=_ISSUE_14400_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14400",
        )
        == ""
    )


def test_fr14400_flamingo_cursor2_blocked_for_14131_after_stamp():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": "",
        "require_machine": "any",
    }
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "marchhare"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14400_report_slice_blocks_flamingo_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor2",
        _IDLE_FLAMINGO,
        gc=gc,
    )


def test_fr14400_chair_template_fix_line_elevated_ops_gate():
    assert (
        gitclaim.issue_elevated_fleet_install_ops_reason(
            title="install lag receipt",
            body=_ISSUE_14131_BODY,
            labels=("via-intake",),
        )
        == "elevated_fleet_install_ops"
    )