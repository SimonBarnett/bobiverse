"""Hold on a digest blocks. An unheld open digest does not."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")

REPO = "SimonBarnett/bobiverse"


def _row(num, body, task="FR"):
    return {
        "repo": REPO,
        "task": task,
        "id": str(num),
        "title": "child",
        "body": body,
        "state": "open",
        "labels": ["feature-request"],
    }


def _digest(num):
    return {
        "repo": REPO,
        "task": "FR",
        "id": str(num),
        "title": "Digest: parent",
        "body": "Kind: fr-digest\n",
        "state": "open",
        "labels": ["feature-request", "fr-digest"],
    }


def test_hold_on_epic_blocks_child_of_unheld_phase_digest():
    epic = _digest(9793)
    epic["labels"] = ["feature-request", "fr-digest", "hold"]
    epic["body"] = "Kind: fr-digest\n"
    phase = _digest(9795)
    phase["body"] = "Depends-on: #9793\nKind: fr-digest\n"
    child = _row(9803, "Depends-on: #9795\n", task="FR")
    doc = {"unaccepted": [epic, phase, child], "accepted": [], "done": []}
    keys = gitclaim.open_fr_issue_keys(doc)
    why = gitclaim.depends_gate_reason(child, doc, open_keys=keys)
    assert why == gitclaim.DEPENDS_HELD_REASON, why
    assert gitclaim.depends_gate_reason(phase, doc, open_keys=keys) == (
        gitclaim.DEPENDS_HELD_REASON
    )


def test_unheld_open_digest_does_not_block_fr_fix_or_mrb():
    parent = _digest(9798)
    doc = {"unaccepted": [parent], "accepted": [], "done": []}
    keys = gitclaim.open_fr_issue_keys(doc)
    for task in ("FR", "FIX", "MRB"):
        child = _row(9810, "Depends-on: #9798\n", task=task)
        why = gitclaim.depends_gate_reason(child, doc, open_keys=keys)
        assert why is None, (task, why)


def test_absent_closed_parent_is_not_unknown():
    """A depend missing from every queue bucket is not a positive OPEN."""
    child = _row(9810, "Depends-on: #9798\n")
    doc = {"unaccepted": [child], "accepted": [], "done": []}
    why = gitclaim.depends_gate_reason(child, doc, open_keys=set(), issue_open=None)
    assert why is None


def test_fr10059_closed_parent_clears():
    child = _row(9810, "Depends-on: #9798\n")
    doc = {"unaccepted": [child], "accepted": [], "done": []}
    why = gitclaim.depends_gate_reason(
        child,
        doc,
        open_keys=set(),
        issue_open=lambda repo, num: False,
    )
    assert why is None


def test_fr10059_assign_reason_names_the_open_issue():
    child = _row(9810, "Depends-on: #9798\n", task="FIX")
    assert gitclaim._depends_open_assign_reason(child) == "depends-on open #9798"
