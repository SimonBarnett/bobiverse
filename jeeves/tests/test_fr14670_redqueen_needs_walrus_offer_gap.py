"""FR #14670: shop_listen ACK must refuse walrus-pinned #14359 on redqueen-cursor2."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
from repo_layout import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402
import shop_listen  # noqa: E402

TITLE_14359 = (
    "regression: walrus .jeeves outbox.pos still 0 after ircJeeves restart (#14342 tip not live)"
)
BODY_14359 = (
    "walrus ircJeeves RUNNING after restart. "
    "Outbox path Administrator `.jeeves\\outbox.txt`. "
    "Install tip with #14344 outbox stall watch."
)

_ISSUE_14670_TITLE = "offer-gap: #14359 needs-walrus offered to redqueen-cursor2"
_ISSUE_14670_BODY = (
    "Where: Jeeves assign to redqueen-cursor2 for FR #14359 despite gitclaim hard pin. "
    "Fix: chair shop_listen should refuse when infer_require_machine=walrus and seat!=walrus."
)


def _row_stale_any_needs_walrus_label() -> dict:
    return {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#14359",
        "seq": 1,
        "ts": "t",
        "line": "FR SimonBarnett/bobiverse#14359",
        "title": TITLE_14359,
        "body": gitclaim._body_for_queue(BODY_14359),
        "labels": ["feature-request", "via-intake", "needs-walrus"],
        "require_machine": "any",
        "state": "open",
    }


def test_fr14670_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14670") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14670_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14670_TITLE,
            body=_ISSUE_14670_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14670",
        )
        == ""
    )


def test_fr14670_accept_job_by_ref_refuses_redqueen_cursor2(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    row = _row_stale_any_needs_walrus_label()
    assert gitclaim.row_require_machine(row) == "walrus"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="redqueen-cursor2",
        channel="#redqueen",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14359",
    )
    assert st == "refused"
    assert job is None
    doc = gitclaim._load_queue_unlocked(home)
    assert len(doc.get("unaccepted") or []) == 1
    assert not doc.get("accepted")


def test_fr14670_accept_job_by_ref_ok_for_walrus(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="walrus-1",
        channel="#walrus",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14359",
    )
    assert st == "ok"
    assert job is not None


def test_fr14670_accept_offered_refuses_redqueen_cursor2(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    row = _row_stale_any_needs_walrus_label()
    row["offered_to"] = "redqueen-cursor2"
    row["offered_channel"] = "#redqueen"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = gitclaim.accept_offered(home, "redqueen-cursor2", "#redqueen")
    assert st == "refused"
    assert job is None


def test_fr14670_handle_shop_ack_refused_keeps_row_unaccepted(tmp_path, monkeypatch):
    """handle_shop_worker_line must early-return on refused ACK (no ledger busy / no accepted row)."""
    import registered_machines

    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"redqueen", "walrus"})
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_row_stale_any_needs_walrus_label()], "accepted": [], "done": []},
    )
    res = shop_listen.handle_shop_worker_line(
        home,
        nick="redqueen-cursor2",
        channel="#redqueen",
        body="ACK FR SimonBarnett/bobiverse#14359",
        post_fn=lambda _p: 204,
    )
    assert res.get("handled") is True
    assert res.get("status") == "refused"
    assert res.get("webhook") is None
    doc = gitclaim._load_queue_unlocked(home)
    assert len(doc.get("unaccepted") or []) == 1
    assert not doc.get("accepted")