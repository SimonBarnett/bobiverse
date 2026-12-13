"""FR #14582: mrb_merge_gate.linked_fr_hold_check_refs must load common depends_on under monitor shadow."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import mrb_merge_gate as gate
from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"


def test_fr14582_load_common_depends_on_under_monitor_shadow(monkeypatch):
    mon = str(MONITOR)
    monkeypatch.syspath_prepend(mon)
    sys.modules.pop("depends_on", None)
    import depends_on as shadowed  # noqa: F401

    assert shadowed.__file__ and "tools" in shadowed.__file__.replace("\\", "/")
    mod = gate._load_common_depends_on()
    assert hasattr(mod, "parse_depends_on")


def test_fr14582_linked_fr_hold_check_refs_follows_depends_on_parent():
    def fake_body(repo, n, token=None):
        if int(n) == 14404:
            return "Depends-on: SimonBarnett/bobiverse#14403\n"
        return ""

    refs = gate.linked_fr_hold_check_refs(
        "SimonBarnett/bobiverse",
        "Closes SimonBarnett/bobiverse#14404",
        None,
        fetch_body=fake_body,
    )
    keys = set(refs)
    assert ("SimonBarnett/bobiverse", 14404) in keys
    assert ("SimonBarnett/bobiverse", 14403) in keys