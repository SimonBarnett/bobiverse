"""FR #11393: tray menu matches grok-build-fleet mock; no Workers or OpenCode keys UI."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO, ROOT

TRAY = ROOT / "tray" / "dialogs" / "BobTray.cs"
ABOUT = ROOT / "tray" / "dialogs" / "BobAbout.cs"
WATCH = ROOT / "tray" / "tools" / "Watch-BobTray.ps1"
MOCK = REPO / "docs" / "mocks" / "grok-build-fleet" / "home.html"
VISION_TRAY = REPO / "docs" / "feature-request-grok-build-tray-menu-2026-12-01.md"


def test_fr11393_vision_doc():
    text = VISION_TRAY.read_text(encoding="utf-8")
    assert "Workers" in text and "OpenCode" in text
    assert "grok-build-fleet/home.html" in text


def test_fr11393_mock_no_workers_or_opencode_item():
    mock = MOCK.read_text(encoding="utf-8")
    menu = mock.split("<menu>", 1)[1].split("</menu>", 1)[0]
    assert "Workers" not in menu
    assert "OpenCode" not in menu
    for label in ("Plan", "Weights", "About"):
        assert f"<li>{label}</li>" in mock


def test_fr11393_bob_tray_menu_ctor_no_workers_or_opencode_keys():
    src = TRAY.read_text(encoding="utf-8-sig")
    ctor = src[src.index("internal class TrayContext") : src.index("ToolStripMenuItem Item(string text")]
    assert 'new ToolStripMenuItem("Workers")' not in ctor
    assert 'MenuItems.Add("Workers")' not in ctor
    assert "No Workers submenu" in ctor
    assert "ShowOpencodeKeysFromAbout" not in ctor
    assert "new AboutForm(root, ShowOpencodeKeysFromAbout)" not in src
    assert "new AboutForm(root)" in src or "AboutForm(root)" in src


def test_fr11393_about_no_opencode_keys_button():
    about = ABOUT.read_text(encoding="utf-8-sig")
    form = about[about.index("internal class AboutForm") : about.index("internal static class AboutProgram")]
    assert "OpenCode keys" not in form
    assert "opencodeKeys" not in form


def test_fr11393_watch_menu_strip_no_workers_or_opencode_keys():
    text = WATCH.read_text(encoding="utf-8-sig")
    start = text.index("$miStatus = $menu.Items.Add('Status')")
    end = text.index("$notify.ContextMenuStrip = $menu")
    menu_build = "\n".join(
        ln for ln in text[start:end].splitlines() if not ln.strip().startswith("#")
    )
    for needle in ("Grok", "Cursor", "Open Code", "OpenCode Free", "OpenCode Paid", "OpenCode keys"):
        assert needle not in menu_build, needle
    assert "$menu.Items.Add('Workers')" not in menu_build
    assert "ToolStripMenuItem('Workers')" not in menu_build


def test_fr11393_watch_about_no_opencode_keys():
    text = WATCH.read_text(encoding="utf-8-sig")
    fn = text[text.index("function Show-BobTrayAbout") : text.index("function Close-BobTrayDialogs")]
    assert "OpenCode keys" not in fn
    assert "opencodeKeys" not in fn


def test_fr11393_headless_opencode_store_flags_remain():
    """Key store CLI helpers stay for migration/scripts; no tray UI."""
    src = TRAY.read_text(encoding="utf-8-sig")
    assert "--opencode-key-write" in src
    assert "class OpencodeKeysStore" in src
    assert "SeedOpencodeKeyChoices" not in src
    assert "ShowOpencodeKeysFromAbout" not in src