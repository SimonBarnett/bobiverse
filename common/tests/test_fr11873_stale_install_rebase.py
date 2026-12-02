"""FR #11873: heal stale mid-rebase install checkouts on service start sync."""

from __future__ import annotations

from repo_layout import ROOT

COMMON = ROOT / "scripts" / "Bobiverse-Common.ps1"
PRODUCT_TESTS = ROOT / "tests" / "test_worktree_sync_020.py"


def test_fr11873_common_pins_rebase_quit():
    text = COMMON.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert "FR #11873" in text
    sync_fn = text.split("function Sync-BobiverseWorkTree")[1].split("function Test-BobiverseSplitRepo")[0]
    assert "@('rebase', '--quit')" in sync_fn
    assert "@('rebase', '--abort')" in sync_fn
    assert "switch', '-q', $Branch" in sync_fn
    assert "Test-BobiverseLiveJobSeatAtRoot" in text


def test_fr11873_product_tests_present():
    text = PRODUCT_TESTS.read_text(encoding="utf-8")
    assert "test_fr11873_stale_detached_rebase_returns_to_main" in text
    assert "plant_stale_rebase_install" in text