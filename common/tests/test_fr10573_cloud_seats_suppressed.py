"""FR #10573: honour seat_target=0 / empty-online.disabled before ear cloud !BORED."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")


def test_fr10573_sources_gate_start_from_ear():
    assert "def cloud_seats_suppressed" in ECW
    assert "read_bridge_seat_target" in ECW
    assert "empty_online_disabled" in ECW
    idx = ECW.index("def start_from_ear")
    window = ECW[idx : idx + 1200]
    assert "cloud_seats_suppressed" in window
    assert 'log_line("suppressed"' in window
    assert window.index("cloud_seats_suppressed") < window.index("run_pair")