"""FR #12345: covering loader must not leak _common into later idle_seats fixtures."""
from __future__ import annotations

import importlib

import pytest


def test_covering_loader_does_not_shadow_common_for_idle_seats(monkeypatch):
    """Run the first covering test then an idle_seats import uses real _common."""
    import test_fr12040_monitor_covering as covering

    covering.test_fr11965_ensure_loads_chair_log_freshness(monkeypatch)
    # Fresh import path: idle_seats should not see a stale file-loaded _common.
    sys_modules_common = importlib.import_module("jeeves.tools.monitor._common")
    assert hasattr(sys_modules_common, "ensure_script_dir_on_path")
    # Overlay tests import idle_seats at collection; ensure module still loads.
    idle = importlib.import_module("jeeves.tools.monitor.idle_seats")
    assert callable(idle.check)