"""FR #14476: runtime_failure must not intake-spam environmental disk-full errors."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import runtime_failure  # noqa: E402


def test_fr14476_report_skips_disk_full(monkeypatch, tmp_path):
    posts: list[tuple[str, str]] = []

    def fake_post(title, body, **kw):
        posts.append((title, body))
        return {"ok": True}

    monkeypatch.setenv("BOB_RUNTIME_FAILURE_DIR", str(tmp_path / "rf"))
    runtime_failure._SEEN.clear()
    exc = OSError(112, "There is not enough space on the disk.")
    r = runtime_failure.report(
        "tray", exc, site="trayDigestTimer.Write-BobIrcStatus", filer_post=fake_post
    )
    assert r.get("skipped") == "disk_full"
    assert posts == []