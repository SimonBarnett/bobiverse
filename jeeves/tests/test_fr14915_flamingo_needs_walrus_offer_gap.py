"""FR #14915: #14842 needs-walrus must stay off flamingo-cursor2 after #14849."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path
from unittest import mock

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import ear_cloud_workers as ecw
import gitclaim  # noqa: E402
import shop_listen  # noqa: E402

TITLE_14842 = "FR: walrus Jeeves disk_starvation still missing merged 14840 FreeGB probe"
BODY_14842 = (
    "Depends-on: #14841\n"
    "Fix: sync/install the merged monitor script onto walrus Jeeves and flamingo bob monitor trees.\n"
    "needs-walrus\n"
    "require_machine: walrus\n"
)

_ISSUE_14915_TITLE = "FR #14842 offered to flamingo after needs-walrus hard-pin #14849"
_ISSUE_14915_BODY = (
    "What: Jeeves assigned FR #14842 to flamingo-cursor2 despite needs-walrus and "
    "require_machine: walrus. Fix: chair row_require_machine / offer gate should not "
    "offer #14842 to non-walrus seats."
)

_ISSUE_14842_GH = {
    "title": TITLE_14842,
    "body": BODY_14842,
    "state": "open",
    "labels": [
        {"name": "feature-request"},
        {"name": "via-intake"},
        {"name": "needs-walrus"},
    ],
}


def _row_stale_any_needs_walrus_label() -> dict:
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14842",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14842",
        "title": TITLE_14842,
        "body": gitclaim._body_for_queue(BODY_14842),
        "labels": ["feature-request", "via-intake", "needs-walrus"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14915_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14915") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14915_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14915_TITLE,
            body=_ISSUE_14915_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14915",
        )
        == ""
    )


def test_fr14915_needs_walrus_row_blocked_for_flamingo_cursor2():
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "flamingo-cursor2") is True


def test_fr14915_accept_job_by_ref_refuses_flamingo_cursor2(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="flamingo-cursor2",
        channel="#flamingo",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14842",
    )
    assert st == "refused"
    assert job is None


def test_fr14915_assign_row_refuses_flamingo_cursor2(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    st, detail = gitclaim.assign_row(
        home,
        "flamingo-cursor2",
        "SimonBarnett/bobiverse",
        "FR",
        "14842",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()


def test_fr14915_cloud_require_machine_gate_matches_chair():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=_ISSUE_14842_GH):
        why = ecw.fr_assign_require_machine_gate_reason(
            "SimonBarnett/bobiverse",
            "14842",
            "flamingo-cursor2",
            token="t",
        )
    assert why == "require_machine=walrus"


def test_fr14915_cloud_require_machine_gate_allows_walrus_seat():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=_ISSUE_14842_GH):
        why = ecw.fr_assign_require_machine_gate_reason(
            "SimonBarnett/bobiverse",
            "14842",
            "walrus-1",
            token="t",
        )
    assert why is None


def test_fr14915_require_machine_giveup_line():
    line = ecw.fr_assign_require_machine_giveup_line(
        "FR",
        "SimonBarnett/bobiverse",
        "14842",
        "require_machine=walrus",
    )
    assert line == (
        "GIVEUP FR SimonBarnett/bobiverse#14842 reason=require_machine=walrus"
    )


def test_fr14915_run_one_seat_require_machine_gate_before_ack():
    text = inspect.getsource(ecw.run_one_seat)
    rm = text.index("fr_assign_require_machine_gate_reason(")
    ack = text.index("_receipt(ack_wire, ")
    assert rm < ack