# -*- coding: utf-8 -*-
"""MRB #14082: ircbob_ear must wire live-report stale soften after FR #9503 gate."""
from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools" / "monitor" / "ircbob_ear.py"


def test_mrb14082_soften_called_after_ear_down_gate():
    text = SRC.read_text(encoding="utf-8")
    impl = text.split("def _check_impl(args):", 1)[1]
    gate_idx = impl.index("gate = ear_down_gate(")
    soften_idx = impl.index("findings, stale_overlay, live_report_cache = _soften_stale_digest_with_live_report(")
    assert soften_idx > gate_idx, "stale soften must run after ear_down_gate"
    assert "_gate_machine_ent_with_live_fallback" in text
    assert "digest_source == \"install_root_home\"" in text