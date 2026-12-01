"""FR #8799: stamped-closed FR sticky pins must not file sticky-auto-pin stalls."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import stall_detectors as sd


def _row(**kw) -> dict:
    base = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "ident": "8750",
        "id": "#8750",
        "url": "https://github.com/SimonBarnett/bobiverse/issues/8750",
        "title": "bobiverse-bob-worker FR #8667 lesson backticks corrupted on main",
        "body": "Already fixed on tip #8668.",
        "labels": ["via-intake"],
        "state": "closed",
        "require_machine": "redqueen",
    }
    base.update(kw)
    return base


def test_fr8799_detect_sticky_auto_pin_skips_closed():
    snap = {"unaccepted": [_row()]}
    assert sd.detect_sticky_auto_pin(snap) == []


def test_fr8799_open_sticky_mismatch_still_fires():
    # FR #9256: bobiverse harvest pins are clearable; use a foreign repo for detect.
    row = {
        "task": "FR",
        "repo": "SimonBarnett/other",
        "id": "#1",
        "state": "open",
        "require_machine": "redqueen",
        "title": "fix widget",
        "body": "x",
        "labels": [],
    }
    found = sd.detect_sticky_auto_pin({"unaccepted": [row]})
    assert len(found) == 1
    assert found[0]["id"] == sd.STICKY_PIN_ID
    assert found[0]["evidence"]["row"] == "SimonBarnett/other#1"


def test_fr8799_heal_drops_closed_fr_sticky(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    doc = {"unaccepted": [_row()], "accepted": [], "done": []}
    gitclaim._write_queue(gitclaim.queue_path(home), doc)
    healed = gitclaim.heal_sticky_auto_pin_closed_fr(home)
    assert healed
    after = gitclaim.load_queue(home)
    assert after.get("unaccepted") == []


def test_fr8799_stall_scan_wires_heal_before_detect():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "chair_health.py"
    ).read_text(encoding="utf-8")
    scan = src[src.find("def _stall_scan") :]
    assert "heal_sticky_auto_pin_closed_fr" in scan
    assert scan.find("heal_sticky_auto_pin_closed_fr") < scan.find("detect_all")