"""MRB #14664: mrb_merge_gate loads depends_on by file path, not monitor shadow."""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")

GATE = Path(__file__).resolve().parents[1] / "scripts" / "mrb_merge_gate.py"


def test_mrb14664_linked_fr_hold_uses_path_loader():
    src = GATE.read_text(encoding="utf-8")
    assert "def _load_common_depends_on():" in src
    assert "parse_depends_on = _load_common_depends_on().parse_depends_on" in src
    assert "from depends_on import parse_depends_on" not in src


def test_mrb14664_load_common_depends_on_helper():
    mod = mrb_merge_gate._load_common_depends_on()
    assert hasattr(mod, "parse_depends_on")
    assert mod.parse_depends_on("Depends-on: #1", repo="SimonBarnett/bobiverse")