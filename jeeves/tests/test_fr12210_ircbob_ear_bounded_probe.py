# -*- coding: utf-8 -*-
"""FR #12210: ircbob_ear emits JSON when service/child PowerShell probes stall."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "tools" / "monitor" / "ircbob_ear.py"


def _import_mod():
    sys.path.insert(0, str(MONITOR.parent))
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def test_fr12210_service_timeout_returns_error_state():
    mod = _import_mod()

    def boom(_cmd, *, timeout=None):
        raise subprocess.TimeoutExpired(cmd=["powershell"], timeout=timeout or 1)

    mod._run_powershell_command = boom  # type: ignore[method-assign]
    assert mod._service_state("ircBob") == "error:TimeoutExpired"


def test_fr12210_ear_child_timeout_is_unknown():
    mod = _import_mod()

    def boom(_cmd, *, timeout=None):
        raise subprocess.TimeoutExpired(cmd=["powershell"], timeout=timeout or 1)

    mod._run_powershell_command = boom  # type: ignore[method-assign]
    assert mod._ear_child_count() is None


def test_fr12210_run_check_emits_on_service_timeout(tmp_path: Path, monkeypatch):
    mod = _import_mod()
    digest = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "machines": {
            "marchhare": {
                "online": True,
                "status": "I am online",
                "lastSeen": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
        },
    }
    (tmp_path / "digest.json").write_text(json.dumps(digest), encoding="utf-8")

    def boom(_cmd, *, timeout=None):
        raise subprocess.TimeoutExpired(cmd=["powershell"], timeout=timeout or 1)

    monkeypatch.setattr(mod, "_run_powershell_command", boom)
    monkeypatch.setenv("BOB_IRCBOB_EAR_ENOSPC_REMEDIATE", "0")

    import _common
    from _common import run_check  # noqa: WPS433

    cap = []

    def _emit(payload, c):
        cap.append((payload, c))
        return c

    monkeypatch.setattr(_common, "emit", _emit)
    code = run_check(
        "ircbob_ear",
        "test",
        mod.check,
        ["--digest-home", str(tmp_path)],
    )
    assert code == 1
    assert cap, "expected JSON emit"
    payload, _ = cap[-1]
    assert payload.get("check") == "ircbob_ear"
    assert isinstance(payload.get("findings"), list)
    assert any("unknown" in f.lower() or "error:" in f.lower() for f in payload["findings"])


def test_fr12210_ear_child_ps_uses_get_process():
    mod = _import_mod()
    assert "Get-Process -Name 'bob-ear'" in mod._EAR_CHILD_PS
    assert "Get-CimInstance Win32_Process -Filter" in mod._EAR_CHILD_PS