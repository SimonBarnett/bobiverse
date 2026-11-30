"""FR #10903: SERVICE_TABLE_ENTRY sentinel must use NULL cast, not bare None."""
from __future__ import annotations

import sys

import pytest

from repo_layout import ROOT

SCM_HOST = ROOT / "airc" / "scripts" / "airc_scm_host.py"

needs_win = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows ctypes SCM")


def test_fr10903_dispatcher_uses_sentinel_helper():
    text = SCM_HOST.read_text(encoding="utf-8")
    assert "_service_table_sentinel(table[1])" in text


def test_fr10903_sentinel_row_assigns_without_typeerror():
    if sys.platform != "win32":
        pytest.skip("needs Windows")
    import airc_scm_host as scm

    table = (scm.SERVICE_TABLE_ENTRY * 2)()
    scm._service_table_sentinel(table[1])
    assert table[1].lpServiceName is None
    with pytest.raises(TypeError, match="WinFunctionType"):
        table[1].lpServiceProc = None


@needs_win
def test_fr10903_scm_host_selftest_returns_zero():
    import airc_scm_host as scm

    assert scm.selftest() == 0