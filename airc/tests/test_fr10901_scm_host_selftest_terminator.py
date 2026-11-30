"""FR #10901: airc_scm_host selftest must build SCM table terminator on Windows."""
from __future__ import annotations

import sys

import pytest

from repo_layout import ROOT

SCM_HOST = ROOT / "airc" / "scripts" / "airc_scm_host.py"

needs_win = pytest.mark.skipif(sys.platform != "win32", reason="Windows SCM ctypes")


def test_fr10901_scm_host_no_none_on_lpserviceproc():
    """REGRESSION: assigning None to lpServiceProc raised WinFunctionType TypeError."""
    text = SCM_HOST.read_text(encoding="utf-8")
    assert "lpServiceProc = None" not in text


@needs_win
def test_fr10901_scm_host_selftest_offline():
    import importlib.util

    spec = importlib.util.spec_from_file_location("airc_scm_host", SCM_HOST)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    assert mod.selftest() == 0


@needs_win
def test_fr10901_try_run_returns_false_without_scm():
    import importlib.util

    spec = importlib.util.spec_from_file_location("airc_scm_host2", SCM_HOST)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    assert mod.try_run_as_windows_service(lambda _e: 0) is False