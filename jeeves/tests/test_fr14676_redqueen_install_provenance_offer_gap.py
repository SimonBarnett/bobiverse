"""FR #14676: repeat offer-gap — #14131 must stay off redqueen-cursor1 after PR #14614."""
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

_ISSUE_14676_BODY = (
    "what: Chair assigned FR SimonBarnett/bobiverse#14131 to redqueen-cursor1 again after merged PR #14614 "
    "(#14586 unpin/gates). Issue pins marchhare; Fix forbids non-target cloud install. "
    "where: redqueen-cursor1 run/prompt.txt assign 2026-12-13. "
    "fix: live ircJeeves on redqueen must sync to main tip so row_blocked_for_machine gates #14131 off "
    "redqueen-cursor1; marchhare seat runs fleet jeeves catch-up for #14131."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_CURSOR1 = [{"machine": "redqueen", "nick": "redqueen-cursor1", "state": "idle"}]


def test_fr14676_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14676") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14676_unpins_keep_both_with_fr14586_prior_gap():
    unpins = gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS
    assert ("simonbarnett/bobiverse", "#14586") in unpins
    assert ("simonbarnett/bobiverse", "#14671") in unpins
    assert ("simonbarnett/bobiverse", "#14676") in unpins


def test_fr14676_offer_gap_receipt_unpinned():
    title = "offer-gap: FR #14131 re-offered to redqueen-cursor1 after PR #14614"
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14676_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14676",
        )
        == ""
    )
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14676_BODY + "\nrequire_machine: marchhare\n",
            labels=("via-intake", "needs-marchhare"),
            repo="SimonBarnett/bobiverse",
            ident="#14676",
        )
        == ""
    )
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14676",
        "task": "FR",
        "title": title,
        "body": _ISSUE_14676_BODY,
        "labels": ["via-intake", "needs-marchhare"],
        "require_machine": "marchhare",
        "require_machine_operator": "1",
    }
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == ""


def test_fr14676_redqueen_cursor1_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor1") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14676_report_slice_blocks_redqueen_cursor1():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor1",
        _IDLE_CURSOR1,
        gc=gc,
    )