"""FR #14062 digest: bob.ntsa.uk front door (home, downloads, webhooks).

Pins for child FRs #14063, #14064, #14065 share this module.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WWW = ROOT / "jeeves" / "www" / "irc-ntsa"
HOME = WWW / "index.html"
SITE_CSS = WWW / "site.css"
BOB_DOCS = WWW / "docs" / "bob" / "index.html"
JEEVES_DOCS = WWW / "docs" / "jeeves" / "index.html"

MCP_ROWS = (
    ("bob-agent.ntsa.uk", "SimonBarnett/bob-agent"),
    ("jeeves.ntsa.uk", "SimonBarnett/jeeves-mcp"),
    ("mcp.ntsa.uk", "SimonBarnett/priority-mcp"),
    ("plan.ntsa.uk", "SimonBarnett/skills-visionary"),
)

WHY_IT_MATTERS = (
    "Plain English in, Git out.",
    "Deterministic chair.",
    "Multi-agent fuel.",
    "Training-grade traces.",
)

README_SHOTS = (
    "docs/assets/readme/01-bob-fleet-tray.png",
    "docs/assets/readme/02-halloy-shop-wire.png",
    "docs/assets/readme/03-fleet-irc-presence.png",
)


def _start_here_grid(html: str) -> str:
    m = re.search(r'<div class="grid" id="start-here-grid">(.*?)</div>', html, re.I | re.S)
    assert m, "home page must have #start-here-grid"
    return m.group(1)


def test_home_agent_mcps_and_start_here():
    html = HOME.read_text(encoding="utf-8")
    assert "On this host" not in html
    assert re.search(r"<h2>\s*Agent MCPs\s*</h2>", html, re.I)
    for host, repo in MCP_ROWS:
        assert host in html
        assert f"github.com/{repo}" in html
        assert f'class="git-mark"' in html or "class='git-mark'" in html
    assert 'class="agent-mark"' in html or "class='agent-mark'" in html

    grid = _start_here_grid(html)
    pills = re.findall(r'<span class="pill">([^<]+)</span>', grid)
    assert pills == ["Downloads", "Bob", "Jeeves"], f"Start here pills: {pills}"
    assert "docs/bob/index.html" in grid
    assert "docs/jeeves/index.html" in grid

    assert "6GL for software" in html
    assert "Plan" in html and "Jeeves" in html and "Bob" in html
    for shot in README_SHOTS:
        assert shot in html
        assert (WWW / shot).is_file(), f"missing static asset {shot}"
    assert "Why it matters" in html
    for line in WHY_IT_MATTERS:
        assert line in html

    # Product story sits between Start here and Webhooks.
    assert html.index("Start here") < html.index("Why it matters") < html.index("Webhooks &amp; API")

    css = SITE_CSS.read_text(encoding="utf-8")
    assert re.search(r"\.brand:hover\s*\{[^}]*#f4efe6", css, re.I | re.S)

    bob = BOB_DOCS.read_text(encoding="utf-8")
    for path in ("report.html", "intake.html", "models.html"):
        assert path in bob
    jeeves = JEEVES_DOCS.read_text(encoding="utf-8")
    for path in (
        "git.html",
        "gitlocal.html",
        "hours.html",
        "builds.html",
        "jira.html",
        "gitcust.html",
        "outbound-stall-wake.html",
    ):
        assert path in jeeves
    assert 'class="agent-mark"' in bob
    assert 'class="agent-mark"' in jeeves


def _webhook_tail(html: str) -> str:
    marker = 'margin-top:2rem'
    return html[html.index(marker) :]


def test_mrb14066_webhook_cards_locked_and_mcp_paths():
    """MRB #14066: webhook card copy unchanged; MCP hosts use /mcp where required."""
    import subprocess

    html = HOME.read_text(encoding="utf-8")
    main_html = subprocess.check_output(
        ["git", "show", "origin/main:jeeves/www/irc-ntsa/index.html"],
        cwd=ROOT,
        encoding="utf-8",
    ).replace("\r\n", "\n")
    assert _webhook_tail(html.replace("\r\n", "\n")) == _webhook_tail(main_html)

    assert 'href="https://bob-agent.ntsa.uk/mcp"' in html
    assert 'href="https://jeeves.ntsa.uk/mcp"' in html
    assert 'href="https://mcp.ntsa.uk"' in html
    assert 'href="https://plan.ntsa.uk"' in html