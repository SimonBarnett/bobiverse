"""FR #10573 / #10670: ear cloud suppression honours all seats-off signals."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")


SW = (ROOT / "common" / "scripts" / "startworker.py").read_text(encoding="utf-8")


def test_fr10757_empty_online_not_before_resolve_in_detail():
    """FR #10757 / #10731: empty-online must not gate cloud suppress before kill-switches."""
    fn = ECW.split("def cloud_seats_suppressed_detail", 1)[1].split("\ndef ", 1)[0]
    body = fn.split('"""', 2)[-1]
    before_resolve = body.split("resolve_bob_cloud_disabled", 1)[0]
    assert "empty_online_disabled" not in before_resolve


def test_fr10685_startworker_uses_cloud_seats_suppressed():
    assert "cloud_seats_suppressed_detail" in SW
    idx = SW.index("def decide")
    window = SW[idx : idx + 3200]
    assert "install_root_from_qdir" in window
    assert "seats_off" in window


def test_fr10573_sources_gate_start_from_ear():
    assert "def cloud_seats_suppressed" in ECW
    assert "read_bridge_seat_target" in ECW
    assert "empty_online_disabled" in ECW
    assert "resolve_bob_cloud_disabled" in ECW
    body = re.search(
        r"def cloud_seats_suppressed_detail\((?:.|\n)*?\n\ndef ",
        ECW,
    )
    assert body is not None, "cloud_seats_suppressed_detail body"
    fn = body.group(0)
    detail = fn.split("def cloud_seats_suppressed_detail", 1)[1]
    # FR #10731 / #10757: empty-online must not gate cloud suppress inside this helper;
    # hostile pin stays module-level (empty_online_disabled above) plus #10771 ordering.
    assert "resolve_bob_cloud_disabled" in detail
    assert detail.index("resolve_bob_cloud_disabled") < detail.index("read_bridge_seat_target_detail")
    idx = ECW.index("def start_from_ear")
    # FR #10729 / #10819: pin whole start_from_ear (next top-level def or EOF).
    end = ECW.find("\ndef ", idx + 1)
    window = ECW[idx:end] if end != -1 else ECW[idx:]
    assert "cloud_seats_suppressed_detail" in window
    assert 'log_line("suppressed"' in window
    assert window.index("cloud_seats_suppressed_detail") < window.index("disable_cloud_scheduled_tasks")
    assert "run_pair" in window, "whole start_from_ear body must include run_pair tail"
