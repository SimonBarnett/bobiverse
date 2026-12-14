"""FR #13881: ear_cloud_workers agent_exit_detail reads flattened Grok TUI logs."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

ISSUE_13881_BLOB = (
    "0;grok\x07 Grok Build Welcome to the new Grok Build "
    "Starting session Queued 1 Read and carry out the job"
)


def test_fr13881_agent_session_abort_reason_on_tui_blob():
    assert ecw.agent_session_abort_reason(ISSUE_13881_BLOB) == (
        "agent exited during session start"
    )


def test_fr13881_agent_exit_detail_prefers_session_start(tmp_path: Path):
    log = tmp_path / "agent.log"
    log.write_text(ISSUE_13881_BLOB, encoding="utf-8")
    launcher = tmp_path / "run" / "launch-cursor.ps1"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("$x=1", encoding="utf-8")
    assert ecw.agent_exit_detail(1, [], log, launcher) == (
        "agent exited during session start"
    )
    assert ecw.agent_exit_detail(None, [], log, launcher) == (
        "agent exited during session start"
    )
    assert ecw.is_transient_session_abort(
        ecw.agent_exit_detail(1, [], log, launcher)
    )