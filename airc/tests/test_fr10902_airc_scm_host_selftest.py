"""FR #10902: airc --selftest must not crash assigning None to SCM table lpServiceProc."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

SCM_HOST = ROOT / "airc" / "scripts" / "airc_scm_host.py"
SERVICE = ROOT / "airc" / "scripts" / "airc_console_service.py"

needs_win = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows SCM ctypes")


def _load_scm_host():
    spec = importlib.util.spec_from_file_location("airc_scm_host_fr10902", SCM_HOST)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


@needs_win
def test_fr10902_scm_host_selftest_returns_zero():
    mod = _load_scm_host()
    assert mod.selftest() == 0


@needs_win
def test_fr10902_try_run_as_windows_service_off_scm_returns_false():
    mod = _load_scm_host()
    assert mod.try_run_as_windows_service(lambda _e: 0) is False


@needs_win
def test_fr10902_airc_console_service_selftest_exits_zero():
    r = subprocess.run(
        [sys.executable, str(SERVICE), "--selftest"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "selftest ok" in r.stdout.lower() or "INFO selftest ok" in r.stdout