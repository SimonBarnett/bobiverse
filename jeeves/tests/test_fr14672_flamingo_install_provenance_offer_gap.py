"""FR #14672: repeat offer-gap — #14131 must stay off flamingo-cursor1."""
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

_ISSUE_14672_BODY = (
    "What: Chair assigned FR SimonBarnett/bobiverse#14131 (jeeves install_provenance_lag on marchhare; "
    "body require_machine: marchhare) to flamingo-cursor1 cloud seat again. "
    "Where: run/prompt.txt on flamingo-cursor1; issue body Fix says do not install from non-target cloud seat. "
    "Evidence: issue comments Tick92 regression class; prior flamingo-cursor1/cursor2 GIVEUPs; "
    "#14671 same pattern on redqueen. "
    "Fix: row_require_machine/infer_require_machine should pin marchhare from body stamp; "
    "chair should not offer to flamingo-* for this FR."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_FLAMINGO = [{"machine": "flamingo", "nick": "flamingo-cursor1", "state": "idle"}]

_14131_TRUNCATED_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## What\n"
    "install provenance lag behind tip on marchhare.\n"
)


def test_fr14672_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14672") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14672_offer_gap_receipt_unpinned():
    title = "offer-gap: FR #14131 re-offered to flamingo-cursor1 (needs marchhare)"
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14672_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14672",
        )
        == ""
    )
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14672",
        "task": "FR",
        "title": title,
        "body": _ISSUE_14672_BODY,
        "labels": ["via-intake", "needs-marchhare"],
        "require_machine": "marchhare",
        "require_machine_operator": "1",
    }
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == ""


def test_fr14672_infer_marchhare_from_chair_marker_and_pin_line_truncated_body():
    """Queue row body may lose install_provenance_lag prose past QUEUE_BODY_LIMIT."""
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body=_14131_TRUNCATED_BODY,
        )
        == "marchhare"
    )
    assert (
        gitclaim.infer_require_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body=_14131_TRUNCATED_BODY,
            labels=(),
            repo="SimonBarnett/bobiverse",
            ident="#14131",
        )
        == "marchhare"
    )


def test_fr14672_flamingo_cursor1_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor1") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14672_report_slice_blocks_flamingo_cursor1():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "flamingo-cursor1",
        _IDLE_FLAMINGO,
        gc=gc,
    )


def test_fr14672_unpins_keep_both_with_fr14671_redqueen_gap():
    """MRB fold keep-both: #14672 unpin must coexist with #14671 on the same set."""
    unpins = gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS
    assert ("simonbarnett/bobiverse", "#14671") in unpins
    assert ("simonbarnett/bobiverse", "#14672") in unpins