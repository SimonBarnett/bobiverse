"""FR #14705: mrb3930 / merge gate must not import monitor depends_on under pytest shadow.

build-jeeves collects monitor tests that ``sys.path.insert(0, tools/monitor)``.
A poisoned ``depends_on`` module (no ``parse_depends_on``) must not break
``linked_fr_hold_check_refs`` or ``test_mrb3930_cli_exit_2_without_pass_board``.
"""
from __future__ import annotations

import importlib
import sys

import mrb_merge_gate
from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"


def test_fr14705_linked_fr_hold_under_monitor_path_shadow(monkeypatch):
    monkeypatch.syspath_prepend(str(MONITOR))
    sys.modules.pop("depends_on", None)
    import depends_on as shadowed  # noqa: F401

    assert shadowed.__file__ and "tools" in shadowed.__file__.replace("\\", "/")
    assert not hasattr(shadowed, "parse_depends_on")

    refs = mrb_merge_gate.linked_fr_hold_check_refs(
        "SimonBarnett/bobiverse",
        "Closes SimonBarnett/bobiverse#100\n",
        [],
        fetch_body=lambda *a, **k: "Depends-on: #200\n",
    )
    assert ("SimonBarnett/bobiverse", 100) in refs
    assert ("SimonBarnett/bobiverse", 200) in refs


def test_fr14705_mrb3930_cli_under_monitor_path_shadow(monkeypatch):
    monkeypatch.syspath_prepend(str(MONITOR))
    sys.modules.pop("depends_on", None)
    import depends_on as shadowed  # noqa: F401

    assert not hasattr(shadowed, "parse_depends_on")
    comments = [
        {
            "author_association": "NONE",
            "body": "CI green",
            "created_at": "2026-10-11T01:00:00Z",
        }
    ]
    monkeypatch.setattr(
        mrb_merge_gate, "fetch_issue_comments", lambda *a, **k: comments
    )
    assert mrb_merge_gate.main(["SimonBarnett/bobiverse", "3930"]) == 2