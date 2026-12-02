"""FR #11771: TCP self-test timeout must not fail install; keep WSS on sc config."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_selftest_timeout_warns_and_wss_is_kept():
    text = (ROOT / "airc" / "scripts" / "Install-AircConsole.ps1").read_text(encoding="utf-8-sig")
    assert "WARN FR #11771 connect-selftest tcp timeout; install continues." in text
    assert "tcp connect timeout|network firewall" in text
    assert 'throw "airc connect self-test failed (exit $probeCode). See the install log."' in text
    assert "--transport " in text
    assert "--ws-url" in text
    # The old unconditional throw on any non-zero self-test is gone.
    assert 'throw "airc connect self-test failed (exit $LASTEXITCODE). See the install log."' not in text
