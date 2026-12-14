"""FR #14753: sibling MRB PASS must not re-offer the FR implementer seat."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"
IMPLEMENTER = "flamingo-cursor2"
REVIEWER = "flamingo-cursor1"
OTHER = "flamingo-cursor3"
PR = 14748


def _mrb(**extra):
    row = {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{PR}",
        "seq": 1,
        "ts": "t",
        "line": f"MRB {REPO}#{PR}",
        "url": f"https://github.com/{REPO}/pull/{PR}",
        "mergeable": True,
        "mergeable_state": "clean",
        "implementer_seat": IMPLEMENTER,
        "author_seat": IMPLEMENTER,
    }
    row.update(extra)
    return row


def _digest(home: Path) -> None:
    registered_machines.save_registered(home, {"flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    for nick in (IMPLEMENTER, REVIEWER, OTHER):
        wid = nick.split("-")[-1]
        digest["machines"]["flamingo"]["workers"][wid] = {"state": "idle"}
    bobreport.save_digest(home, digest)


def _queue_pass_awaiting_merge(home: Path) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_mrb()],
            "accepted": [],
            "done": [
                _mrb(
                    result="PASS",
                    done_by=REVIEWER,
                    nick=REVIEWER,
                )
            ],
        },
    )


def test_fr14753_implementer_empty_after_sibling_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _digest(tmp_path)
    _queue_pass_awaiting_merge(tmp_path)

    def pr_open(repo: str, num: str) -> bool:
        return repo == REPO and str(num).lstrip("#") == str(PR)

    assert (
        gitclaim.offer_focus_top(
            tmp_path, IMPLEMENTER, "#flamingo", pr_exists=pr_open
        )[0]
        == "empty"
    )


def test_fr14753_other_seat_may_still_take_merge_wait_mrb(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _digest(tmp_path)
    _queue_pass_awaiting_merge(tmp_path)

    def pr_open(repo: str, num: str) -> bool:
        return repo == REPO and str(num).lstrip("#") == str(PR)

    st, job = gitclaim.offer_focus_top(
        tmp_path, OTHER, "#flamingo", pr_exists=pr_open
    )
    assert st == "ok"
    assert job is not None
    assert str(job.get("task") or "").upper() == "MRB"


def test_fr14753_assign_refuses_implementer_after_sibling_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _digest(tmp_path)
    _queue_pass_awaiting_merge(tmp_path)

    def pr_open(repo: str, num: str) -> bool:
        return repo == REPO and str(num).lstrip("#") == str(PR)

    st, detail = gitclaim.assign_row(
        tmp_path,
        IMPLEMENTER,
        REPO,
        "MRB",
        str(PR),
        pr_exists=pr_open,
    )
    assert st == "refused"
    assert "14753" in str(detail) or "implementer" in str(detail).lower()


def test_fr14753_helper_only_when_pass_on_record(tmp_path):
    doc = {
        "v": 1,
        "unaccepted": [_mrb()],
        "accepted": [],
        "done": [],
    }
    assert not gitclaim.mrb_implementer_blocked_after_sibling_pass(
        doc, _mrb(), IMPLEMENTER, home=tmp_path
    )