"""Front door: Jeeves Agent download card, home Agent MCPs, webhook leads."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from repo_layout import REPO

WWW = REPO / "jeeves" / "www" / "irc-ntsa"
PAGE = WWW / "downloads" / "index.html"
SCRIPT = WWW / "downloads" / "jeeves-agent.js"
HOME = WWW / "index.html"
CSS = WWW / "site.css"


def test_download_cards_copy_and_button_row():
    html = PAGE.read_text(encoding="utf-8")
    assert 'data-product="jeeves-agent"' in html
    assert html.index('data-product="jeeves-agent"') < html.index('data-product="airc"')
    assert "not yet released" in html
    assert 'src="/downloads/jeeves-agent.js"' in html
    assert html.count('class="card-actions"') >= 6
    for sentence in (
        "puts a small tray icon on the desktop",
        "not on every desk",
        "day-to-day work in Priority",
        "deciding what to build",
        "not the Windows service that is Jeeves",
        "remote console",
    ):
        assert sentence in html
    assert "btn-primary" not in html
    css = CSS.read_text(encoding="utf-8")
    assert ".brand:hover" in css
    assert "#f4efe6" in css
    assert ".card-actions" in css


def test_home_agent_mcps_and_start_here():
    html = HOME.read_text(encoding="utf-8")
    assert "On this host" not in html
    assert "Agent MCPs" in html
    for host in (
        "https://bob-agent.ntsa.uk",
        "https://jeeves.ntsa.uk",
        "https://mcp.ntsa.uk",
        "https://plan.ntsa.uk",
    ):
        assert host in html
    for repo in (
        "SimonBarnett/bob-agent",
        "SimonBarnett/jeeves-mcp",
        "SimonBarnett/priority-mcp",
        "SimonBarnett/skills-visionary",
    ):
        assert repo in html
    assert 'aria-label="Git repository"' in html
    assert "docs/bob/index.html" in html
    assert "docs/jeeves/index.html" in html
    assert "Commands &amp; settings" not in html
    for image in (
        "01-bob-fleet-tray.png",
        "02-halloy-shop-wire.png",
        "03-fleet-irc-presence.png",
    ):
        assert image in html
    bob = (WWW / "docs" / "bob" / "index.html").read_text(encoding="utf-8")
    jeeves = (WWW / "docs" / "jeeves" / "index.html").read_text(encoding="utf-8")
    assert "webhooks/report.html" in bob
    assert "webhooks/intake.html" in bob
    assert "webhooks/models.html" in bob
    assert "/jeeves/commands" in jeeves
    assert 'href="/jeeves"' in jeeves
    assert "webhooks/git.html" in jeeves
    assert "webhooks/outbound-stall-wake.html" in jeeves
    assert "health-local" not in bob
    assert "health-local" not in jeeves


def test_webhook_leads():
    home = HOME.read_text(encoding="utf-8")
    assert "The live picture of the fleet" in home
    docs = WWW / "docs" / "webhooks"
    for name in (
        "index.html",
        "report.html",
        "intake.html",
        "git.html",
        "health-local.html",
    ):
        text = (docs / name).read_text(encoding="utf-8")
        assert 'data-lead="1"' in text


def test_jeeves_agent_pick(tmp_path: Path):
    node = shutil.which("node")
    assert node, "node is required"
    payload = [
        {"draft": True, "tag_name": "draft", "assets": [{"name": "JeevesAgent.exe"}]},
        {
            "draft": False,
            "prerelease": False,
            "tag_name": "v1",
            "published_at": "2026-12-08T00:00:00Z",
            "html_url": "https://github.com/SimonBarnett/jeeves-mcp/releases/tag/v1",
            "assets": [
                {"name": "JeevesAgent.exe", "browser_download_url": "https://example.test/JeevesAgent.exe"},
                {"name": "JeevesAgent.exe.sha256", "browser_download_url": "https://example.test/JeevesAgent.exe.sha256"},
            ],
        },
    ]
    runner = tmp_path / "pick.js"
    runner.write_text(
        """
const fs = require('fs');
const vm = require('vm');
const payload = JSON.parse(process.argv[2]);
const js = fs.readFileSync(process.argv[3], 'utf8');
const sandbox = { globalThis: {}, console };
vm.createContext(sandbox);
vm.runInContext(js, sandbox);
const api = sandbox.globalThis.BobiverseJeevesAgentDownloads;
const hit = api.pick(payload);
const miss = api.pick([]);
process.stdout.write(JSON.stringify({ tag: hit && hit.tag_name, empty: api.EMPTY, miss: miss }));
""",
        encoding="utf-8",
    )
    import subprocess
    out = subprocess.check_output(
        [node, str(runner), json.dumps(payload), str(SCRIPT)],
        text=True,
    )
    data = json.loads(out)
    assert data["tag"] == "v1"
    assert data["empty"] == "not yet released"
    assert data["miss"] is None
