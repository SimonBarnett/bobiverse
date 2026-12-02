"""FR SimonBarnett/jeeves-mcp#55: do not offer/assign MRB after PR closed (duplicate class)."""
from __future__ import annotations

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/jeeves-mcp"
NUM = 52


def _mrb_row():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "seq": 1,
        "ts": "t",
        "line": f"MRB {REPO}#{NUM}",
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "mergeable": True,
        "mergeable_state": "clean",
    }


def _queue(home, *, unaccepted=None, snap_open=None):
    body = {
        "v": 1,
        "unaccepted": list(unaccepted or []),
        "accepted": [],
        "done": [],
    }
    if snap_open is not None:
        body["resync_open_pulls"] = {REPO: list(snap_open)}
        body["resync_fetched_repos"] = [REPO]
    gitclaim._write_queue(gitclaim.queue_path(home), body)


def test_fr55_drop_resync_open_pull_helper():
    doc = {
        "resync_open_pulls": {REPO: ["#51", f"#{NUM}"]},
        "resync_fetched_repos": [REPO],
    }
    assert gitclaim._drop_resync_open_pull(doc, REPO, f"#{NUM}")
    assert f"#{NUM}" not in doc["resync_open_pulls"][REPO]
    assert "#51" in doc["resync_open_pulls"][REPO]


def test_fr55_webhook_closed_shrinks_resync_snap(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _queue(tmp_path, unaccepted=[_mrb_row()], snap_open=[f"#{NUM}"])
    claim = gitclaim.GitClaim(
        repo=REPO,
        task="MRB",
        id=f"#{NUM}",
        event="pull_request",
        action="closed",
        line="",
        merged=False,
    )
    changed = gitclaim.apply_queue_event(tmp_path, claim)
    assert changed in ("updated", "removed")
    doc = gitclaim.load_queue(tmp_path)
    assert f"#{NUM}" not in (doc.get("resync_open_pulls") or {}).get(REPO, [])
    left = [r for r in doc.get("unaccepted") or [] if r.get("task") == "MRB"]
    assert left == []


def test_fr55_offer_skips_mrb_absent_from_resync_snap(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["workers"] = {"1": {"state": "idle"}}
    bobreport.save_digest(tmp_path, digest)
    _queue(tmp_path, unaccepted=[_mrb_row()], snap_open=[])
    st, job = gitclaim.offer_focus_top(tmp_path, "marchhare-1", "#marchhare")
    assert st == "empty"
    assert job is None


def test_fr55_awaiting_merge_still_offerable_when_absent_from_resync_snap():
    """PASS + merge-on-green must stay offerable until merge even when snap drops the pull."""
    row = _mrb_row()
    doc = {
        "v": 1,
        "resync_open_pulls": {REPO: []},
        "resync_fetched_repos": [REPO],
        "done": [
            {
                "task": "MRB",
                "repo": REPO,
                "id": f"#{NUM}",
                "result": "PASS",
                "line": f"DONE MRB {REPO}#{NUM} PASS",
            }
        ],
    }
    assert gitclaim.mrb_row_offerable(row, pr_exists=lambda _r, _n: True, doc=doc) is True


def test_fr55_assign_refuses_mrb_absent_from_resync_snap(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {"nick": "marchhare-1", "state": "idle", "kind": "grok", "start_model": "grok-4"}
    ]
    bobreport.save_digest(tmp_path, digest)
    _queue(tmp_path, unaccepted=[_mrb_row()], snap_open=[])
    st, why = gitclaim.assign_row(tmp_path, "marchhare-1", REPO, "MRB", str(NUM))
    assert st == "refused"
    assert "not in the unaccepted queue" in str(why) or "open pull" in str(why).lower()