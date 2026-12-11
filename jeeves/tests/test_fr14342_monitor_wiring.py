"""FR #14342: monitor runner lists outbox_pos_stall."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_invoke_monitor_check_includes_outbox_pos_stall():
    text = (ROOT / "jeeves/scripts/Invoke-JeevesMonitorCheck.ps1").read_text(
        encoding="utf-8"
    )
    assert "outbox_pos_stall" in text
    assert (ROOT / "jeeves/tools/monitor/outbox_pos_stall.py").is_file()