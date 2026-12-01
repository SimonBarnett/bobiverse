"""FR #11424: dead ``parse_copilot_cmd`` removed from focus_ignore (FR #11363 Bob parser)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import focus_ignore as fi  # noqa: E402


def test_focus_ignore_has_no_parse_copilot_cmd():
    assert not hasattr(fi, "parse_copilot_cmd")


def test_copilot_handoff_flag_still_wired():
    assert callable(fi.copilot_enabled)
    assert callable(fi.set_copilot_enabled)
    assert callable(fi.copilot_handoff_allowed)