"""Hostile pin for harvest lesson intake in_ens_daae90fd5a81 / MRB #11109.

FR #11105 removed chair ledger touch-block for MRB/UAT; pins audit-only behavior + harvest tip.
"""
from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from common.scripts import gitclaim

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP_D52 = "<!-- harvest-tip:intake-in_ens_d52ccf6c6edb -->"
LESSON = (
    "FR #10999/#11100/#11105: _ledger_blocks does not refuse MRB/UAT on ledger touch "
    "(audit-only); giveup + fr_done still block; repo UAT needs_human keys off giveup-all "
    "not touch-only; workers own self-UAT."
)


def test_ledger_blocks_docstring_touch_audit_only_fr11105():
    text = inspect.getdoc(gitclaim._ledger_blocks) or ""
    assert "FR #11105" in text
    assert "MRB/UAT are **not** blocked by ledger ``touch``" in text
    assert "MRB: no ledger-touch block" not in text


def test_fr_touch_does_not_block_uat_or_mrb(tmp_path):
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


def test_mrb11109_harvest_tip_d52ccf6c6edb_before_eof():
    """Optional pin: enforces tip order once intake-in_ens_d52ccf6c6edb is on main."""
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    if TIP_D52 not in text:
        pytest.skip("optional harvest tip not on main yet")
    assert LESSON in text
    eof = "<!-- harvest-lessons-eof -->"
    assert text.index(TIP_D52) < text.index(LESSON) < text.index(eof)