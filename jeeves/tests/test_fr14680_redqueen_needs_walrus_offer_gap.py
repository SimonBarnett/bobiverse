"""FR #14680: #14359 needs-walrus must refuse redqueen-cursor1 ACK and clear sticky offer."""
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

_ISSUE_14680_TITLE = (
    "offer-gap: needs-walrus FR #14359 offered to redqueen-cursor1"
)
_ISSUE_14680_BODY = (
    "Where: Jeeves assigned FR #14359 to redqueen-cursor1 despite needs-walrus label. "
    "Fix: route #14359 to walrus Jeeves agent only; seat GIVEUP require_machine=walrus."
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


def test_fr14680_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14680") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14680_offer_gap_receipt_stays_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title=_ISSUE_14680_TITLE,
            body=_ISSUE_14680_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#14680",
        )
        == ""
    )


def test_fr14680_accept_job_by_ref_refuses_redqueen_cursor1(tmp_path, monkeypatch):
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
        nick="redqueen-cursor1",
        channel="#redqueen",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14359",
    )
    assert st == "refused"
    assert job is None
    doc = gitclaim._load_queue_unlocked(home)
    kept = doc["unaccepted"][0]
    assert kept.get("require_machine") == "walrus"
    assert not doc.get("accepted")


def test_fr14680_refused_ack_clears_sticky_offered_to_redqueen_cursor1(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    row = _row_stale_any_needs_walrus_label()
    row["offered_to"] = "redqueen-cursor1"
    row["offered_channel"] = "#redqueen"
    row["offered_ts"] = "2026-12-13T22:47:00+00:00"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = shop_listen.accept_job_by_ref(
        home,
        nick="redqueen-cursor1",
        channel="#redqueen",
        repo="SimonBarnett/bobiverse",
        task="FR",
        ident="#14359",
    )
    assert st == "refused"
    assert job is None
    doc = gitclaim._load_queue_unlocked(home)
    kept = doc["unaccepted"][0]
    assert not kept.get("offered_to")
    assert kept.get("require_machine") == "walrus"


def test_fr14680_handle_shop_ack_refused_cursor1_keeps_row_unaccepted(tmp_path, monkeypatch):
    import registered_machines

    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    registered_machines.save_registered(home, {"redqueen", "walrus"})
    row = _row_stale_any_needs_walrus_label()
    row["offered_to"] = "redqueen-cursor1"
    row["offered_channel"] = "#redqueen"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    res = shop_listen.handle_shop_worker_line(
        home,
        nick="redqueen-cursor1",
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
    assert not doc["unaccepted"][0].get("offered_to")