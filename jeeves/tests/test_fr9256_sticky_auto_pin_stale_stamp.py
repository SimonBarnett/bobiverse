"""FR #9256: bobiverse stale require_machine stamps must not file sticky-auto-pin."""
from __future__ import annotations

import json
from pathlib import Path

import gitclaim
import stall_detectors as sd


def _row(repo, ident, title, body, require_machine, labels=None, operator=False):
    row = {
        "task": "FR",
        "repo": repo,
        "ident": str(ident),
        "id": f"#{ident}",
        "url": f"https://github.com/{repo}/issues/{ident}",
        "title": title,
        "body": body,
        "require_machine": require_machine,
        "labels": labels or [],
    }
    if operator:
        row["require_machine_operator"] = "1"
    return row


def test_fr9256_bobiverse_stale_flamingo_stamp_not_sticky():
    """Class #9250: stamped flamingo on implement-anywhere bobiverse FR, infer ''."""
    row = _row(
        "SimonBarnett/bobiverse",
        "9250",
        "Models catalogue: Bob ear reports each machine's CLI model lists",
        "Bob ear on each fleet machine runs locally installed CLIs.",
        "flamingo",
    )
    snap = {"unaccepted": [row]}
    assert sd.detect_sticky_auto_pin(snap) == []
    assert gitclaim.row_reinfer_clearable_sticky_pin(row)


def test_fr9256_non_bobiverse_still_fires_when_stamp_lacks_cue():
    snap = {
        "unaccepted": [
            _row(
                "SimonBarnett/a-search",
                "9999",
                "plain search bug",
                "no pin keywords here",
                "redqueen",
            )
        ]
    }
    found = sd.detect_sticky_auto_pin(snap)
    assert len(found) == 1
    assert found[0]["id"] == sd.STICKY_PIN_ID


def test_fr9256_heal_clears_stale_stamp(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    row = _row(
        "SimonBarnett/bobiverse",
        "9250",
        "implement anywhere",
        "no pin",
        "flamingo",
    )
    q = {"unaccepted": [row], "accepted": []}
    gitclaim.queue_path(home).write_text(
        json.dumps(q, indent=2), encoding="utf-8"
    )
    healed = gitclaim.heal_sticky_auto_pin_stale_stamp(home)
    assert len(healed) == 1
    assert "9250" in healed[0]
    doc = gitclaim.load_queue(home)
    loaded = doc["unaccepted"][0]
    assert not str(loaded.get("require_machine") or "").strip()


def test_fr9256_operator_pin_still_sticky_when_mismatch():
    row = _row(
        "SimonBarnett/bobiverse",
        "100",
        "plain docs",
        "no cues",
        "flamingo",
        operator=True,
    )
    snap = {"unaccepted": [row]}
    found = sd.detect_sticky_auto_pin(snap)
    assert len(found) == 1


def test_fr9256_chair_stall_scan_wires_heal_before_detect():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "chair_health.py"
    ).read_text(encoding="utf-8")
    scan = src[src.find("def _stall_scan") : src.find("def _log_token_source_once")]
    assert "heal_sticky_auto_pin_stale_stamp" in scan
    assert scan.find("heal_sticky_auto_pin_stale_stamp") < scan.find(
        "findings = stall_detectors.detect_all"
    )