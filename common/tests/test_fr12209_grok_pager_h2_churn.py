"""FR #12209: grok-pager h2 stream churn detection + Start-Bob InstallRoot dot trim."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from repo_layout import ROOT

START_BOB = ROOT / "bob" / "scripts" / "Start-Bob.ps1"


def _line(ts: str, msg: str) -> str:
    return json.dumps({"ts": ts, "msg": msg, "lvl": "warn"})


def test_fr12209_detect_h2_churn_requires_daemon_starts_and_h2_markers():
    sys.path.insert(0, str(ROOT / "common" / "scripts"))
    import grok_pager_restart as gpr  # noqa: WPS433

    now = datetime(2026, 12, 2, 17, 20, tzinfo=timezone.utc)
    lines = [
        _line("2026-12-02T17:10:00Z", "surface channel failed; reopening"),
        _line("2026-12-02T17:10:01Z", "agent-host shell output stream failed"),
        _line("2026-12-02T17:10:02Z", "h2 protocol error from background service"),
        _line("2026-12-02T17:11:00Z", "agent-host daemon started"),
        _line("2026-12-02T17:12:00Z", "agent-host daemon started"),
        _line("2026-12-02T17:13:00Z", "agent-host daemon started"),
    ]
    churn = gpr.detect_grok_pager_h2_churn(lines, now=now, window_s=900, min_daemon_starts=3)
    assert churn is not None
    assert churn["daemon_starts"] >= 3
    assert churn["h2_hits"] >= 1
    assert gpr.fingerprint_for("redqueen") == "grok-pager:agent-host-h2-churn:redqueen"


def test_fr12209_wer_crash_lines_do_not_affect_churn_counter():
    sys.path.insert(0, str(ROOT / "common" / "scripts"))
    import grok_pager_restart as gpr  # noqa: WPS433

    now = datetime(2026, 12, 2, 17, 20, tzinfo=timezone.utc)
    lines = [
        _line("2026-12-02T17:10:00Z", "Application Error Event ID 1000"),
        _line("2026-12-02T17:11:00Z", "agent-host daemon started"),
    ]
    assert gpr.detect_grok_pager_h2_churn(lines, now=now, min_daemon_starts=1) is None


def test_fr12209_start_bob_trims_trailing_dot_on_install_root():
    text = START_BOB.read_text(encoding="utf-8")
    assert "FR #12209" in text
    assert "TrimEnd" in text and "InstallRoot" in text