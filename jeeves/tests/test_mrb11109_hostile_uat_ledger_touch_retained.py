"""Hostile pin for harvest lesson intake in_ens_daae90fd5a81 / MRB #11109.

FR #11105: durable ``touch`` no longer refuses MRB/UAT (supersedes #11109 UAT-touch lesson).
"""
from __future__ import annotations

import inspect

from common.scripts import gitclaim


def test_ledger_blocks_docstring_fr11105_no_touch_block():
    text = inspect.getdoc(gitclaim._ledger_blocks) or ""
    assert "FR #11105" in text
    assert "not** blocked by ledger ``touch``" in text
    assert "MRB: no ledger-touch block" not in text


def test_fr_touch_blocks_neither_uat_nor_mrb(tmp_path):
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
    assert gitclaim.ledger_blocks(led, uat, "ionos-11") == ""
    assert gitclaim.ledger_blocks(led, mrb, "ionos-11") == ""