"""FR #11771 hostile pin: native install reads prior SCM ImagePath for WSS switches."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_native_irc_tail_preserves_prior_imagepath_transport_and_ws_url():
    text = (ROOT / "airc" / "scripts" / "Install-AircConsole.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "FR #11771: sc config replaces the whole binPath" in text
    assert r"HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName" in text
    assert "-Name ImagePath" in text
    assert "if ($nativeIrcTail -notmatch '(?i)--transport\\s')" in text
    assert "priorImg -match '(?i)--transport\\s+(\\S+)'" in text
    assert "priorImg -match '(?i)--ws-url" in text
    assert '$nativeIrcTail += " --ws-url `"$priorWs`""' in text