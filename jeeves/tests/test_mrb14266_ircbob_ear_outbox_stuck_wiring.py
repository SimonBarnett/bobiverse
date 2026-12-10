# -*- coding: utf-8 -*-
"""MRB #14266: ircbob_ear wires FR #14264 outbox-stuck after stale soften + heal path."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools" / "monitor" / "ircbob_ear.py"
ECW = Path(__file__).resolve().parents[2] / "common" / "scripts" / "ear_cloud_workers.py"


def test_mrb14266_outbox_stuck_finding_after_soften_and_heal_wired():
    text = SRC.read_text(encoding="utf-8")
    impl = text.split("def _check_impl(args):", 1)[1]
    soften_idx = impl.index(
        "findings, stale_overlay, live_report_cache = _soften_stale_digest_with_live_report("
    )
    stuck_idx = impl.index("stuck_pos = _outbox_stuck_pos_eq_len_finding(")
    heal_idx = impl.index("outbox_stuck_heal = _heal_outbox_stuck_pos_eq_len(")
    assert stuck_idx > soften_idx
    assert heal_idx > stuck_idx
    assert 'payload["fingerprint"] = OUTBOX_STUCK_POS_EQ_LEN_FP' in impl
    assert "ear:outbox_stuck_pos_eq_len" in text


def test_mrb14266_announce_seat_error_uses_ear_outbox_drain_stuck():
    text = ECW.read_text(encoding="utf-8")
    chunk = text.split("def announce_seat_error(", 1)[1].split("\ndef ", 1)[0]
    assert "ear_outbox_drain_stuck" in chunk
    assert "if ear_outbox_drain_stuck(ear_outbox):" in chunk