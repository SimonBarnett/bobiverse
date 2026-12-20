"""FR #14823: idle_seats main() must not close receipts on chair-local silence alone."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import idle_seats  # noqa: E402


def test_fr14823_maybe_clear_deferred_when_live_probe_still_starved(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    cleared: list[str] = []

    def _fake_clear(*_a, **_k):
        cleared.append("yes")
        return []

    monkeypatch.setattr(idle_seats, "_chair_clear_idle_with_open_when_healed", _fake_clear)
    monkeypatch.setattr(
        idle_seats,
        "probe_idle_with_open_starve_for_receipt_reconcile",
        lambda _a: True,
    )
    payload = {
        "ok": True,
        "source": "local",
        "idle_seats": [],
        "offerable_for_live_seats": 0,
        "findings": [],
    }
    out = idle_seats.maybe_clear_idle_with_open_receipt_when_verified(
        chair, digest, payload, idle_seats.EXIT_OK
    )
    assert out == []
    assert cleared == []


def test_fr14823_main_skips_receipt_clear_when_live_probe_starves(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    (digest / "digest.json").write_text(json.dumps({"machines": {}}), encoding="utf-8")
    cleared: list[str] = []

    def _fake_clear(*_a, **_k):
        cleared.append("yes")
        return []

    def _local_ok(_args):
        return (
            {
                "ok": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
                "notes": [],
            },
            idle_seats.EXIT_OK,
        )

    monkeypatch.setattr(idle_seats, "check", _local_ok)
    monkeypatch.setattr(idle_seats, "_chair_clear_idle_with_open_when_healed", _fake_clear)
    monkeypatch.setattr(
        idle_seats,
        "probe_idle_with_open_starve_for_receipt_reconcile",
        lambda _a: True,
    )

    code = idle_seats.main(
        [
            "--chair-home",
            str(chair),
            "--digest-home",
            str(digest),
            "--no-intervene",
            "--no-chair-heal",
        ]
    )
    assert code == idle_seats.EXIT_OK
    assert cleared == []