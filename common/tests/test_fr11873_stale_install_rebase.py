"""FR #11873: heal stale mid-rebase install checkouts on service start sync."""

from __future__ import annotations

from repo_layout import ROOT

COMMON = ROOT / "scripts" / "Bobiverse-Common.ps1"
PRODUCT_TESTS = ROOT / "tests" / "test_worktree_sync_020.py"


def test_fr11873_common_pins_rebase_quit():
    text = COMMON.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    idx = text.find("FR #11873")
    assert idx > 0
    window = text[idx : idx + 2200]
    assert "@('rebase', '--quit')" in window
    assert "@('rebase', '--abort')" in window
    assert "Test-BobiverseLiveJobSeatAtRoot" in text


def test_fr11873_product_tests_present():
    text = PRODUCT_TESTS.read_text(encoding="utf-8")
    assert "test_fr11873_stale_detached_rebase_returns_to_main" in text
    assert "plant_stale_rebase_install" in text