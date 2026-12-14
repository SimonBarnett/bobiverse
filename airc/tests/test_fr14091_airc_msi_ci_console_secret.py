"""FR #14091: build-airc-msi wires console NickServ GUID secret like Ergo (PR soft-skip)."""
from __future__ import annotations

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-airc-msi.yml"


def _wf() -> str:
    return WF.read_text(encoding="utf-8")


def test_fr14091_airc_msi_workflow_wires_console_secret():
    text = _wf()
    assert "AIRC_PACK_CONSOLE_PASSWORD" in text
    assert "secrets.AIRC_PACK_CONSOLE_PASSWORD" in text
    assert "FR #14091" in text
    assert "pull_request" in text and "soft-skip" in text
    assert "config/console.password" in text or "config\\console.password" in text
    assert "value not printed" in text.lower() or "not printed" in text
    assert "MANIFEST would contain console" in text or "refuse: MANIFEST" in text