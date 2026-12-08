"""FR #14103: front-door HTML keeps FR #7457/#7458/#8705/#7643 contracts after #14066."""

from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

HOME = REPO / "jeeves" / "www" / "irc-ntsa" / "index.html"
DOWNLOADS = REPO / "jeeves" / "www" / "irc-ntsa" / "downloads" / "index.html"


def test_fr14103_home_mcp_and_tray_links():
    html = HOME.read_text(encoding="utf-8")
    assert 'href="https://mcp.ntsa.uk"' in html
    assert "Priority MCP" in html
    assert "Priority · mcp.ntsa.uk" not in html
    assert "docs/tray/index.html" in html or "docs/tray" in html


def test_fr14103_downloads_plan_copy_no_banned_words():
    html = DOWNLOADS.read_text(encoding="utf-8")
    assert "from skills-visionary" not in html.lower()
    assert "The Windows installer for Plan Agent." in html
    assert 'data-role="card-actions"' in html
    assert 'data-role="assets"' not in html