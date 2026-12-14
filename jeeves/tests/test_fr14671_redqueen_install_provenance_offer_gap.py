"""FR #14671: repeat offer-gap — #14131 must stay off redqueen-cursor2."""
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

_ISSUE_14671_BODY = (
    "What: Chair offered FR #14131 (require_machine: marchhare, jeeves install_provenance_lag "
    "on marchhare) to redqueen-cursor2 cloud seat. "
    "Fix: honor require_machine pin in chair offer path; marchhare seat must run fleet jeeves update."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14131",
    "task": "FR",
    "title": "jeeves install on marchhare is 51 commits behind tip",
}

_IDLE_CURSOR2 = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]

_14131_TRUNCATED_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## What\n"
    "install provenance lag behind tip on marchhare.\n"
)


def test_fr14671_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14671") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14671_offer_gap_receipt_unpinned():
    title = "offer-gap: FR #14131 offered to redqueen (needs marchhare)"
    assert (
        gitclaim.infer_require_machine(
            title=title,
            body=_ISSUE_14671_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14671",
        )
        == ""
    )
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14671",
        "task": "FR",
        "title": title,
        "body": _ISSUE_14671_BODY,
        "labels": ["via-intake", "needs-marchhare"],
        "require_machine": "marchhare",
        "require_machine_operator": "1",
    }
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_require_machine(row) == ""


def test_fr14671_infer_marchhare_from_chair_marker_and_pin_line_truncated_body():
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


def test_fr14671_redqueen_cursor2_blocked_for_14131_after_stamp():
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
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False


def test_fr14671_report_slice_blocks_redqueen_cursor2():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor2",
        _IDLE_CURSOR2,
        gc=gc,
    )