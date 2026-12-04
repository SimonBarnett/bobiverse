"""FR #11857: the harvest name Invoke-JeevesAgentBobWebProbe is a real script."""
from __future__ import annotations

from repo_layout import REPO

SCRIPT = REPO / "jeeves" / "scripts" / "Invoke-JeevesAgentBobWebProbe.ps1"


def test_probe_script_delegates_in_a_child_process() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "webhooks_up_with_chair" in text
    assert "Start-Process" in text
    assert "Invoke-JeevesMonitorCheck.ps1" in text
    assert "JeevesAgentBobWebProbeExit" in text
