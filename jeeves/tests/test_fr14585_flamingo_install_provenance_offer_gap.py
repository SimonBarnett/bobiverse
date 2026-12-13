"""FR #14585: repeat offer-gap — #14131 must stay off flamingo-cursor2 cloud seats."""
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

_ISSUE_14585_BODY = (
    "What: Jeeves assigned FR SimonBarnett/bobiverse#14131 to flamingo-cursor2; issue body "
    "requires fleet install/update of jeeves on marchhare (install_provenance_lag) and says "
    "Do not install from a non-target cloud seat. Where: chair offer to flamingo-cursor2. "
    "Evidence: gh issue #14131 body require_machine: marchhare; flamingo seat GIVEUP blocked "
    "non-target cloud seat. Fix: gate offer to marchhare (hard pin or row stamp) or exclude "
    "install_provenance_lag ops FRs from cloud flamingo seats."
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


def test_fr14585_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14585") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14585_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: #14131 marchhare install FR offered to flamingo-cursor2",
            body=_ISSUE_14585_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14585",
        )
        == ""
    )
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="offer-gap: #14131 marchhare install FR offered to flamingo-cursor2",
            body=_ISSUE_14585_BODY,
        )
        == ""
    )


def test_fr14585_canonical_title_pins_without_body_or_hard_pin():
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body="",
        )
        == "marchhare"
    )
    assert (
        gitclaim.infer_require_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body="",
            labels=(),
            repo="SimonBarnett/bobiverse",
            ident="#99991",
        )
        == "marchhare"
    )


def test_fr14585_flamingo_cursor2_blocked_for_14131_after_stamp():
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


def test_fr14585_report_slice_blocks_flamingo_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor2",
        _IDLE_FLAMINGO,
        gc=gc,
    )


def test_fr14585_chair_template_fix_line_elevated_ops_gate():
    assert (
        gitclaim.issue_elevated_fleet_install_ops_reason(
            title="install lag receipt",
            body=_ISSUE_14131_BODY,
            labels=("via-intake",),
        )
        == "elevated_fleet_install_ops"
    )