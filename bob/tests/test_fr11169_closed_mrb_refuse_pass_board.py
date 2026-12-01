"""FR #11169: stale MRB must not post PASS board when the pull head is CLOSED."""
from __future__ import annotations

import bob_worker as bw
import opencode_delivery as od

WT = r"D:\jobs\bobiverse\mrb-11169"
OB = r"D:\jobs\bobiverse\mrb-11169\.bob\outbox.txt"
KEY = "MRB SimonBarnett/bobiverse#11169"
REF = "SimonBarnett/bobiverse#11169"


def test_fr11169_typed_delivery_giveup_on_closed():
    text = od.opencode_typed_delivery(
        KEY,
        closes_ref=REF,
        outbox=OB,
        pr_state="CLOSED",
        head_ref="docs/mrb-11160",
    )
    assert "CLOSED (unmerged)" in text
    assert "Do not post an MRB PASS board" in text
    assert "mrb_merge_gate" in text
    assert f"GIVEUP MRB {REF} mrb-head-closed" in text
    assert "DONE MRB" not in text


def test_fr11169_finish_prompt_giveup_on_closed(monkeypatch):
    def fake_finish(job_key, directory="", *, run=None):
        return "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", "gh-headRefOid", "CLOSED"

    monkeypatch.setattr("opencode_seat_contract.finish_reviewed_sha", fake_finish)
    text = bw.opencode_job_finish_steps(job_key=KEY, worktree=WT, outbox=OB)
    assert "FR #11169" in text
    assert "mrb-head-closed" in text
    assert "Do not post MRB PASS" in text
    assert "MRB PASS @" not in text


def test_fr11169_open_mrb_unchanged():
    text = od.opencode_typed_delivery(
        KEY,
        closes_ref=REF,
        outbox=OB,
        pr_state="OPEN",
    )
    assert "GIVEUP" not in text
    assert "Post MRB PASS or MRB FAIL" in text