"""MRB re-offer pin: !status workers: busy uses Queue.Counts().Busy (FR #13344)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CMD = ROOT / "jeeves" / "service" / "commands" / "status" / "Command.cs"


def test_status_workers_busy_uses_queue_counts_busy():
    text = CMD.read_text(encoding="utf-8")
    assert "workers: busy={counts.Busy}" in text
    assert "Counts()" in text