"""FR #13888: agent_failure_sentence skips Grok TUI prefix lines like SeatWire."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw

NON_SESSION_BLOB = "0;grok\nConnection timed out"


def test_fr13888_agent_failure_sentence_skips_grok_tui_prefix():
    assert ecw.agent_failure_sentence(NON_SESSION_BLOB) == "Connection timed out"


def test_fr13888_agent_failure_sentence_skips_agent_exit_line():
    assert ecw.agent_failure_sentence("agent-exit 1\nlaunch_failed") == "launch_failed"


def test_fr13888_agent_exit_detail_after_grok_prefix(tmp_path: Path):
    log = tmp_path / "agent.log"
    log.write_text(NON_SESSION_BLOB, encoding="utf-8")
    launcher = tmp_path / "launch-cursor.ps1"
    launcher.write_text("$x=1", encoding="utf-8")
    assert ecw.agent_exit_detail(1, [], log, launcher) == "Connection timed out"