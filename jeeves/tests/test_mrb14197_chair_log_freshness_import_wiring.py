"""MRB #14197: hostile pin FR #14196 import path via _common try_load helper."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

COMMON = REPO / "jeeves" / "tools" / "monitor" / "_common.py"
CHAIR = REPO / "jeeves" / "tools" / "monitor" / "chair_progress.py"
CMD = REPO / "jeeves" / "tools" / "monitor" / "cmd_trace_stall.py"


def test_mrb14197_try_load_swallows_import_error():
    common = COMMON.read_text(encoding="utf-8")
    idx = common.index("def try_load_chair_log_freshness_module")
    chunk = common[idx : idx + 1200]
    assert "except ImportError" in chunk
    assert "return None" in chunk


def test_mrb14197_monitor_checks_delegate_to_try_load():
    for path in (CHAIR, CMD):
        text = path.read_text(encoding="utf-8")
        assert "try_load_chair_log_freshness_module" in text
        assert "from _common import" in text or "from _common import try_load_chair_log_freshness_module" in text