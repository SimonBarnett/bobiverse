"""FR #10720: status-vs-alive must not relaunch; orphan sweep must not kill peer tray engines."""
from __future__ import annotations

from repo_layout import ROOT

CS = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"


def _heal_block() -> str:
    t = CS.read_text(encoding="utf-8-sig")
    return t[t.index("void HealEngine()") : t.index("void HealEngine()") + 4500]


def test_fr10720_status_vs_alive_does_not_set_kill_latch():
    heal = _heal_block()
    assert "FR #10720" in heal
    assert 'writerReason == "status-vs-alive"' in heal
    assert "killForStatus" in heal
    assert heal.index("status-vs-alive") < heal.index("KillEngineTree")


def test_fr10720_orphan_sweep_only_own_children():
    t = CS.read_text(encoding="utf-8-sig")
    k = t.index("void KillOrphanTrayEngines()")
    orphan = t[k : k + 2200]
    assert "FR #10720" in orphan or "FR #9526" in orphan
    assert "ParentProcessId" in orphan
    assert "myPid" in orphan or "myPid)" in orphan
    assert orphan.index("ParentProcessId") < orphan.index("engine-orphan-kill")