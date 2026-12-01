"""FR #11024: Services.msc hide SDDL must not deny BA/SU (blocks SYSTEM); helper fallbacks."""
from __future__ import annotations

import re

from repo_layout import ROOT

HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"
SCM = ROOT / "common" / "scripts" / "Invoke-BobiverseServiceScm.ps1"
CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"


def _read(p) -> str:
    return p.read_text(encoding="utf-8")


def test_fr11024_hide_sddl_no_ba_su_deny():
    t = _read(HIDE)
    assert "FR #11024" in t or "11024" in t
    m = re.search(r"return\s+'([^']+)'", t)
    assert m, "hide SDDL string"
    sddl = m.group(1)
    assert sddl.startswith("D:(D;;DCLCWPDTSD;;;IU)")
    assert not re.search(r"\(D;;[^)]*;;;BA\)", sddl)
    assert not re.search(r"\(D;;[^)]*;;;SU\)", sddl)
    assert "(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)" in sddl


def test_fr11024_cmdlet_denied_treats_hidden_as_denied():
    t = _read(SCM)
    block = t[t.index("function Test-BobiverseServiceCmdletDenied") : t.index("function Test-BobiverseScAccessDenied")]
    assert "Cannot find any service" in block
    assert "return $true" in block
    assert "FR #11024" in block


def test_fr11024_get_state_does_not_throw_on_missing_cmdlet():
    t = _read(CTRL)
    block = t[t.index("function Get-AircServiceState") : t.index("function Invoke-AircServiceControlAction")]
    assert "throw" not in block
    assert "Get-BobiverseServiceScState" in block


def test_fr11024_locked_doc_sddl_matches_script():
    """LOCKED block in hide-03 doc must match Get-BobiverseAircServicesMscHideSddl."""
    doc = _read(ROOT / "airc" / "docs" / "feature-request-airc-hide-03-sddl-msc-2026-11-22.md")
    hide = _read(HIDE)
    m_doc = re.search(
        r"```text\n(D:\(D;;DCLCWPDTSD;;;IU\)[^\n]+)\n```",
        doc,
    )
    m_hide = re.search(r"return\s+'([^']+)'", hide)
    assert m_doc and m_hide
    assert m_doc.group(1) == m_hide.group(1)
