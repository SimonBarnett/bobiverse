"""FR #9264 superseded by FR #11393: no OpenCode keys tray UI; headless store remains."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ABOUT = ROOT / "tray" / "dialogs" / "BobAbout.cs"
TRAY = ROOT / "tray" / "dialogs" / "BobTray.cs"
WATCH = ROOT / "tray" / "tools" / "Watch-BobTray.ps1"
DOCS = ROOT / "docs" / "bob-tray-dialogs.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr11393_aboutform_has_no_opencode_keys_button():
    text = _read(ABOUT)
    about = text[text.index("internal class AboutForm") : text.index("internal static class AboutProgram")]
    assert "OpenCode keys" not in about
    assert "opencodeKeys" not in about


def test_fr11393_tipform_about_has_no_opencode_keys_wiring():
    src = _read(TRAY)
    assert "ShowOpencodeKeysFromAbout" not in src
    assert "SeedOpencodeKeyChoices" not in src
    assert 'MenuItems.Add("OpenCode keys")' not in src
    assert "new AboutForm(root)" in src


def test_fr11393_ps_about_fallback_has_no_opencode_keys_button():
    text = _read(WATCH)
    fn = text[text.index("function Show-BobTrayAbout") : text.index("function Close-BobTrayDialogs")]
    assert "OpenCode keys" not in fn


def test_fr6309_headless_store_still_documented():
    text = DOCS.read_text(encoding="utf-8")
    assert "6309" in text or "opencode-key-write" in text
    assert "class OpencodeKeysStore" in _read(TRAY) or "--opencode-key-write" in _read(TRAY)


def test_fr9264_bobtray_cs_utf8_no_bom():
    raw = TRAY.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "BobTray.cs must not start with UTF-8 BOM"


def test_fr9264_bobabout_cs_utf8_no_bom():
    raw = ABOUT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "BobAbout.cs must not start with UTF-8 BOM"