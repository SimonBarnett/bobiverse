"""MRB #14596: Install-BobEarNetHostHotpatch rollback restores the three-file bundle."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarNetHostHotpatch.ps1"


def test_mrb14596_rollback_script_lists_full_host_bundle():
    text = INSTALL.read_text(encoding="utf-8-sig")
    start = text.index("$rollbackLines = @(")
    chunk = text[start : start + 900]
    for leaf in ("bob-ear.dll", "bob-ear.deps.json", "bob-ear.runtimeconfig.json"):
        assert leaf in chunk, leaf
    assert "elseif (Test-Path -LiteralPath $dest)" in chunk