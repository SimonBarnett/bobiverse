"""FR #14034: offer-gap for #12193 offered to flamingo; hard pin + meta unpin."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402


def test_fr14034_offer_gap_meta_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="FR 12193 re-offered to flamingo cloud seat (install provenance ops)",
            body=(
                "Jeeves offered FR SimonBarnett/bobiverse#12193 to flamingo-cursor2 "
                "though PR #12315 already merged the tool. "
                "Fix: offer #12193 only to marchhare-class seats."
            ),
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14034",
        )
        == ""
    )


def test_fr14034_flamingo_seat_cannot_take_12193():
    assert gitclaim.row_require_machine(
        {
            "repo": "SimonBarnett/bobiverse",
            "id": "#12193",
            "title": "bob install on marchhare is 148 commits behind tip",
            "body": "Machine marchhare.",
            "require_machine": "",
        }
    ) == "marchhare"
    assert not gitclaim.seat_matches_require_machine("flamingo-cursor2", "marchhare")
    assert gitclaim.seat_matches_require_machine("marchhare-cursor1", "marchhare")