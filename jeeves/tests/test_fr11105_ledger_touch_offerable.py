"""FR #11105: ledger touch must not refuse MRB/UAT offers (FR #10999 residual)."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS = _REPO_ROOT / "common" / "scripts"
for p in (str(_SCRIPTS),):
    if p not in sys.path:
        sys.path.insert(0, p)

import gitclaim  # noqa: E402


def _row(task: str, ident: str, refs=None):
    return {
        "repo": "SimonBarnett/bobiverse",
        "task": task,
        "id": f"#{ident}",
        "repo_uat": task == "UAT" and ident == "0",
        "refs": list(refs or []),
    }


def test_fr11105_mrb_fr_touch_not_ledger_blocked():
    led = {
        "v": 1,
        "touch": {
            "simonbarnett/bobiverse#7": {"flamingo-10": ["FR"]},
        },
        "giveup": {},
    }
    mrb = _row("MRB", "12", refs=["#7"])
    assert gitclaim._ledger_blocks(led, mrb, "flamingo-10") == ""


def test_fr11105_uat_cycle_touch_not_ledger_blocked():
    led = {
        "v": 1,
        "touch": {
            "simonbarnett/bobiverse#269": {"marchhare-1": ["FR"]},
            "simonbarnett/bobiverse#623": {"marchhare-2": ["MRB"]},
        },
        "giveup": {},
    }
    uat = _row("UAT", "0", refs=["#269"])
    assert gitclaim._ledger_blocks(led, uat, "marchhare-1") == ""
    assert gitclaim._ledger_blocks(led, uat, "marchhare-2") == ""


def test_fr11105_giveup_still_blocks():
    key = gitclaim._lkey("SimonBarnett/bobiverse", "#0")
    led = {
        "v": 1,
        "touch": {},
        "giveup": {key: {"marchhare-3": ["UAT"]}},
    }
    uat = _row("UAT", "0")
    why = gitclaim._ledger_blocks(led, uat, "marchhare-3")
    assert "gave up" in why