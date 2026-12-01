"""FR #8688 / BOB-33: Agents > Jeeves starts Grok Build and logs it."""
from pathlib import Path

from repo_layout import REPO

TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"


def _fn(text: str, start: str, end: str) -> str:
    i = text.find(start)
    assert i >= 0, start
    j = text.find(end, i)
    assert j > i
    return text[i:j]


def test_compiled_jeeves_click_starts_vendored_agent():
    src = TRAY.read_text(encoding="utf-8-sig")
    block = _fn(src, 'ToolStripMenuItem miJeeves', "menu.Items.Add(miAgents)")
    assert "StartJeevesExe()" in block
    start_fn = _fn(src, "void StartJeevesExe()", "string PlanFuelPath()")
    assert 'action", "start exe"' in start_fn or "start exe" in start_fn


def test_ps_jeeves_click_starts_vendored_agent():
    src = WATCH.read_text(encoding="utf-8-sig")
    block = _fn(src, "$miJeeves.Add_Click", "$miWeights.Add_Click")
    assert "Start-BobTrayJeevesExe" in block
    assert "vendor\\jeeves\\JeevesAgent.exe" in src
