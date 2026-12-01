"""FR #9052: chair heals bobiverse sticky auto-pin before stall scan (FR #4512)."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import stall_detectors as sd

REPO = "SimonBarnett/bobiverse"


def _row(**extra) -> dict:
    row = {
        "task": "MRB",
        "repo": REPO,
        "id": "#8922",
        "url": f"https://github.com/{REPO}/issues/8922",
        "title": "lesson(harvest): web.config canonical write",
        "body": "Refs #8826 webhooks CI.",
        "labels": ["via-intake", "harvest-lesson"],
        "require_machine": "marchhare",
    }
    row.update(extra)
    return row


def test_fr9052_heal_clears_marchhare_sticky_on_bobiverse_harvest(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [_row()], "accepted": [], "done": []},
    )
    # FR #9256: harvest rows are clearable in detect; heal still rewrites stale stamps.
    snap = {"unaccepted": [_row()]}
    assert sd.detect_sticky_auto_pin(snap) == []
    healed = gitclaim.heal_sticky_auto_pin_mismatch(tmp_path)
    assert healed
    assert "8922" in healed[0]
    doc = gitclaim.load_queue(tmp_path)
    rm = str(doc["unaccepted"][0].get("require_machine") or "").lower()
    assert rm in {"", "any", "none", "*", "-"}
    snap2 = {"unaccepted": doc["unaccepted"]}
    assert sd.detect_sticky_auto_pin(snap2) == []


def test_fr9052_operator_pin_not_healed(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [_row(require_machine_operator=True)],
            "accepted": [],
            "done": [],
        },
    )
    assert gitclaim.heal_sticky_auto_pin_mismatch(tmp_path) == []
    doc = gitclaim.load_queue(tmp_path)
    assert doc["unaccepted"][0].get("require_machine") == "marchhare"


def test_fr9052_non_bobiverse_sticky_not_healed(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    row = {
        "task": "FR",
        "repo": "SimonBarnett/a-search",
        "id": "#9999",
        "title": "plain search bug",
        "body": "no pin",
        "labels": [],
        "require_machine": "redqueen",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    assert gitclaim.heal_sticky_auto_pin_mismatch(tmp_path) == []
    assert gitclaim.load_queue(tmp_path)["unaccepted"][0]["require_machine"] == "redqueen"


def test_fr9052_needs_walrus_label_not_cleared(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    row = _row(
        task="FR",
        id="#9001",
        title="walrus-only ops",
        labels=["needs-walrus", "via-intake"],
        require_machine="walrus",
    )
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    assert gitclaim.heal_sticky_auto_pin_mismatch(tmp_path) == []
    assert gitclaim.load_queue(tmp_path)["unaccepted"][0]["require_machine"] == "walrus"


def test_fr9052_stall_scan_wires_heal_before_detect():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "chair_health.py"
    ).read_text(encoding="utf-8")
    scan = src[src.find("def _stall_scan") :]
    assert "heal_sticky_auto_pin_mismatch" in scan
    assert "pin_healed" in scan
    assert scan.index("heal_sticky_auto_pin_mismatch") < scan.index("detect_all")