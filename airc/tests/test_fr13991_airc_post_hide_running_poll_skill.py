"""FR #13991: bobiverse-airc skill documents FR #13966 pre-hide RUNNING poll."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"
INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"

ANCHOR = "<!-- harvest-tip:intake-in_ens_8615774b4806 -->"
NEEDLE = (
    "Wait-BobiverseAircFleetServiceState -Want RUNNING -Seconds 90 after fleet start "
    "and before Set-BobiverseAircServicesMscHide (FR #13966)"
)


def test_fr13991_skill_post_hide_running_poll_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "RUNNING via=" in window


def test_fr13991_install_waits_running_before_hide():
    t = INSTALL.read_text(encoding="utf-8")
    assert "FR #13966" in t
    wait_idx = t.index("Wait-BobiverseAircFleetServiceState")
    hide_idx = t.index("Set-BobiverseAircServicesMscHide", t.index("INFO FR #3394 starting Airc"))
    assert wait_idx < hide_idx
    assert "-Seconds 90" in t[wait_idx : wait_idx + 200]