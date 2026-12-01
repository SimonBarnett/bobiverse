"""Hostile pin for harvest lesson intake in_ens_daae90fd5a81 / MRB #11109.

FR #10999/#11100 removed MRB ledger-touch; UAT ledger self-touch (FR/MRB cycle) stays.
"""
from __future__ import annotations

import inspect

from common.scripts import gitclaim


def test_ledger_blocks_docstring_mrb_no_touch_uat_keeps_cycle():
    text = inspect.getdoc(gitclaim._ledger_blocks) or ""
    assert "MRB: no ledger-touch block" in text
    assert "FR #2939" in text or "self-UAT" in text
    assert "UAT" in text


def test_fr_touch_blocks_uat_not_mrb(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    gitclaim.ledger_touch(home, "ionos-11", "SimonBarnett/bobiverse", "FR", ["SimonBarnett/bobiverse#100"])
    led = gitclaim.ledger_load(home)
    uat = {
        "repo": "SimonBarnett/bobiverse",
        "task": "UAT",
        "id": "#0",
        "refs": ["#100"],
        "merged_prs": ["#100"],
    }
    mrb = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#100",
        "refs": ["#100"],
    }
    assert "no self-UAT" in gitclaim.ledger_blocks(led, uat, "ionos-11")
    assert gitclaim.ledger_blocks(led, mrb, "ionos-11") == ""