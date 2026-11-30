"""FR #10573: honour seat_target=0 before ear cloud !BORED (not empty-online.disabled)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")


def test_fr10573_sources_gate_start_from_ear():
    assert "def cloud_seats_suppressed" in ECW
    assert "read_bridge_seat_target" in ECW
    assert "empty_online_disabled" in ECW
    body = re.search(
        r"def cloud_seats_suppressed\((?:.|\n)*?\n\ndef ",
        ECW,
    )
    assert body is not None, "cloud_seats_suppressed body"
    fn = body.group(0)
    assert "empty_online_disabled" in fn.split("def cloud_seats_suppressed", 1)[1]
    assert "BOB_CLOUD_DISABLED" in fn
    idx = ECW.index("def start_from_ear")
    window = ECW[idx : idx + 1200]
    assert "cloud_seats_suppressed" in window
    assert 'log_line("suppressed"' in window
    assert window.index("cloud_seats_suppressed") < window.index("run_pair")