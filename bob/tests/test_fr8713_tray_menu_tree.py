"""FR #8713 / BOB-06: tray menu tree Status/Agents/Weights/About/Exit (Workers dropped; ear starts seats)."""
from __future__ import annotations

from repo_layout import ROOT

TRAY = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
EVIDENCE = ROOT / "bob" / "docs" / "bob-06-tray-menu-tree-evidence.md"
MOCK = ROOT / "bob" / "docs" / "mocks" / "systray-agents-workers" / "home.html"


def test_evidence():
    text = EVIDENCE.read_text(encoding="utf-8")
    assert "BOB-06" in text
    assert "Agents" in text
    assert "Weights" in text
    assert "no Workers submenu" in text or "Workers dropped" in text


def test_bob_tray_menu_tree_structure():
    src = TRAY.read_text(encoding="utf-8-sig")
    mock = MOCK.read_text(encoding="utf-8")
    for label in ("Status", "Agents", "Weights", "About", "Exit"):
        assert label in mock
        assert f'"{label}"' in src or f"'{label}'" in src
    assert "Workers" not in mock
    # Agents children Plan/Priority/Jeeves — Plan not flat top-level Item helper
    stripped = src.replace('ToolStripMenuItem("Plan")', '')
    assert 'Item("Plan"' not in stripped
    assert '"Plan"' in src
    assert '"Priority"' in src
    assert '"Jeeves"' in src
    # Seats start from the bob ear. Workers is not a systray menu.
    assert 'new ToolStripMenuItem("Workers")' not in src
    assert "SeedAgentChoices(miWorkers" not in src
    assert "menu.Items.Add(miWorkers)" not in src
    i_agents = src.index('new ToolStripMenuItem("Agents")')
    i_weights = src.index('"Weights"')
    assert i_agents < i_weights


def test_fr11364_ctor_comments_no_workers_submenu():
    """Hostile: TrayContext constructor docs must not still describe a Workers submenu."""
    src = TRAY.read_text(encoding="utf-8-sig")
    ctor_start = src.index("internal class TrayContext")
    ctor_end = src.index("void SeedAgentChoices", ctor_start)
    ctor = src[ctor_start:ctor_end]
    assert "Workers{Grok" not in ctor
    assert "No Workers submenu" in ctor
    assert 'new ToolStripMenuItem("Workers")' not in ctor


def test_tipform_menu_tree_structure():
    text = WATCH.read_text(encoding="utf-8")
    assert "$menu.Items.Add('Plan')" not in text
    assert "ToolStripMenuItem('Workers')" not in text
    assert "Weights" in text
    assert "About" in text
    assert "Priority" in text
    assert "Jeeves" in text


def test_fr8713_tipform_opencode_label_stays_open_code_after_refresh_fallbacks():
    """BOB-06: DropDownOpening refresh must not revert Workers > Open Code to OpenCode."""
    watch = (ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1").read_text(encoding="utf-8")
    assert "label = 'Open Code'" in watch
    assert watch.count("id = 'opencode'; label = 'Open Code'") >= 3
    worker = (ROOT / "bob" / "scripts" / "bob_worker.py").read_text(encoding="utf-8")
    assert '("opencode", "Open Code")' in worker
