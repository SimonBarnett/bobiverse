"""FR #14765: #14734 needs-walrus IIS rewrite must stay off redqueen cloud seats."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobreport  # noqa: E402
import focus_ignore as fi  # noqa: E402
import gitclaim  # noqa: E402
import idle_seats  # noqa: E402
import intervene_assign as ia  # noqa: E402
import registered_machines  # noqa: E402
import shop_listen  # noqa: E402

TITLE_14734 = "FR-B: IIS rewrite for /bob/v1/airc"
BODY_14734 = (
    "Depends-on: #14730 #14731\n"
    "On the walrus host, add one IIS rewrite on site irc-ntsa so "
    "^bob/v1/airc reaches 127.0.0.1:7700. Rewrite only."
)

_ISSUE_14765_TITLE = "offer-gap: needs-walrus FR #14734 offered to redqueen-cursor2"
_ISSUE_14765_BODY = (
    "What: Jeeves assigned FR #14734 (label needs-walrus) to redqueen-cursor2. "
    "Fix: honor require_machine=walrus before offer."
)

_MINIMAL_REPORT_ROW = {
    "repo": "SimonBarnett/bobiverse",
    "id": "#14734",
    "task": "FR",
    "title": TITLE_14734,
}

_IDLE_RQ = [{"machine": "redqueen", "nick": "redqueen-cursor2", "state": "idle"}]


def _row_stale_any_needs_walrus_label() -> dict:
    """Queue row before resync refreshed pins — label present, stale require_machine=any."""
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14734",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14734",
        "title": TITLE_14734,
        "body": gitclaim._body_for_queue(BODY_14734),
        "labels": ["feature-request", "needs-walrus"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14765_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14765") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14765_14734_in_require_machine_issue_pins():
    assert (
        gitclaim._REQUIRE_MACHINE_ISSUE_PINS[("simonbarnett/bobiverse", "#14734")]
        == "walrus"
    )


def test_fr14765_hard_pin_14734_walrus():
    assert gitclaim.infer_require_machine(
        title=TITLE_14734,
        body=BODY_14734,
        labels=(),
        repo="SimonBarnett/bobiverse",
        ident="#14734",
    ) == "walrus"


def test_fr14765_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14765_TITLE,
            body=_ISSUE_14765_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14765",
        )
        == ""
    )


def test_fr14765_needs_walrus_label_row_blocked_for_redqueen():
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor2") is True
    gitclaim._stamp_require_machine(row)
    assert row.get("require_machine") == "walrus"


def test_fr14765_report_fields_block_redqueen_without_labels_on_row():
    gc = idle_seats._ensure_gitclaim()
    assert not idle_seats.row_offerable_from_report_fields(
        dict(_MINIMAL_REPORT_ROW),
        "redqueen-cursor2",
        _IDLE_RQ,
        gc=gc,
    )


def test_fr14765_intervene_skips_14734_for_redqueen_on_report_only_row():
    report = {
        "unaccepted": [dict(_MINIMAL_REPORT_ROW)],
        "idle_seats": list(_IDLE_RQ),
    }
    fn = ia._offerable_fn_from_report(report)
    assert fn is not None
    assert not fn(dict(_MINIMAL_REPORT_ROW), "redqueen-cursor2")
    assert ia.plan_assigns(_IDLE_RQ, [dict(_MINIMAL_REPORT_ROW)], offerable_fn=fn) == []


def test_fr14765_accept_job_by_ref_refuses_redqueen_cursor2(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="redqueen-cursor2",
        channel="#redqueen",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14734",
    )
    assert st == "refused"
    assert job is None


def test_fr14765_offer_focus_skips_redqueen_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
    doc = bobreport.empty_digest()
    for mid, nick in (("walrus", "walrus-1"), ("redqueen", "redqueen-cursor2")):
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["worker_list"] = [
            {
                "nick": nick,
                "state": "idle",
                "work": "",
                "updated": "2026-12-14T14:00:00Z",
            }
        ]
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    fi.handle_focus_cmd(home, "hi bobiverse")

    _never = lambda *_a, **_k: False  # noqa: E731
    _open = lambda *_a, **_k: True  # noqa: E731
    st_rq, job_rq = gitclaim.offer_focus_top(
        home,
        "redqueen-cursor2",
        "#redqueen",
        issue_open=_open,
        is_pull=_never,
    )
    assert st_rq == "empty"
    assert job_rq is None


def test_fr14765_assign_row_refuses_redqueen_needs_walrus_label(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"walrus", "redqueen"})
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_row_stale_any_needs_walrus_label()],
            "accepted": [],
            "done": [],
        },
    )
    st, detail = gitclaim.assign_row(
        home,
        "redqueen-cursor2",
        "SimonBarnett/bobiverse",
        "FR",
        "14734",
    )
    assert st == "refused"
    assert "machine" in str(detail).lower()