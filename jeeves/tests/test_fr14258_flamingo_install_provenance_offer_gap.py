"""FR #14258: #14131 install_provenance_lag must not offer to flamingo cloud seats."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402

_ISSUE_14258_BODY = (
    "What: Jeeves assigned FR SimonBarnett/bobiverse#14131 (require_machine: marchhare, "
    "install_provenance_lag fleet update on marchhare) to flamingo-cursor1 cloud seat. "
    "Where: chair offer to #flamingo / infer_require_machine=marchhare on hostname flamingo. "
    "Evidence: gh issue view 14131 body require_machine: marchhare; "
    "python gitclaim.infer_require_machine -> marchhare. "
    "Fix: route install_provenance_lag ops FRs only to matching machine seats; "
    "flamingo seat GIVEUP require_machine=marchhare."
)


def test_fr14258_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14258") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14258_offer_gap_receipt_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="offer-gap: marchhare FR#14131 offered to flamingo-cursor1",
            body=_ISSUE_14258_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14258",
        )
        == ""
    )


def test_fr14258_flamingo_cloud_seat_blocked_for_14131():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": "stale queue slice",
        "labels": ["feature-request", "via-intake"],
        "require_machine": "",
    }
    gitclaim._maybe_pin_install_provenance_lag_row(row)
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == "marchhare"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1") is True
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14258_offer_focus_stamp_heals_any_before_machine_gate():
    """offer_focus_top path: _stamp_require_machine without claim still hard-pins #14131."""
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
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1")