"""MRB #10530: ear_cloud_workers on 001 must block ear_cursor_cloud_pair attach."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IRC = (ROOT / "common" / "scripts" / "irc_agent.py").read_text(encoding="utf-8")


def test_mrb10530_session_skips_pair_when_workers_started():
    marker = "_cloud_workers_started"
    idx = IRC.index("eccp.attach_to_client(self)")
    window = IRC[max(0, idx - 400) : idx + 80]
    assert marker in window
    assert "attach_to_client" in window