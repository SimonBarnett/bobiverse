"""FR #11051: hide SDDL guard under common/scripts (system status query)."""
from __future__ import annotations

from repo_layout import ROOT

HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"


def _read() -> str:
    return HIDE.read_text(encoding="utf-8")


def test_fr11051_hide_guard_function_pins():
    t = _read()
    assert "function Test-BobiverseAircHideSddlAllowsSystemStatusQuery" in t
    assert "FR #11051" in t
    block = t[t.index("function Test-BobiverseAircHideSddlAllowsSystemStatusQuery") : t.index("function Get-BobiverseServiceSdshowDescriptor")]
    # Pin PowerShell -match needles literally (Python re [^)] is a character class, not SDDL text).
    assert r"\(D;;[^)]*;;;BA\)" in block
    assert r"\(D;;[^)]*;;;SU\)" in block
    assert r"\(D;;[^)]*LC[^)]*;;;SY\)" in block


def test_fr11051_set_hide_refuses_lc_deny_sddl():
    t = _read()
    set_block = t[t.index("function Set-BobiverseAircServicesMscHide") : t.index("function Set-BobiverseAircServicesMscHideSelfTest")]
    assert "Test-BobiverseAircHideSddlAllowsSystemStatusQuery" in set_block
    assert "denies SYSTEM status query" in set_block
    assert "throw" in set_block