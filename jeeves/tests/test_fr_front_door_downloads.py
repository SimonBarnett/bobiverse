"""Front door downloads + home copy pins (digest #14062 children)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from repo_layout import REPO

WWW = REPO / "jeeves" / "www" / "irc-ntsa"
DOWNLOADS = WWW / "downloads"
INDEX = DOWNLOADS / "index.html"
JEEVES_AGENT_JS = DOWNLOADS / "jeeves-agent.js"

# Locked paragraphs shared with bob.ntsa.uk home webhook cards (FR #14063+).
DOWNLOAD_CARD_COPY = {
    "bob": (
        "The Windows installer for Bob ear, the service that runs on each fleet worker machine. "
        "It reports usage pools and worker status to the digest, and includes the system-tray app "
        "that shows those figures. Install it on every worker machine."
    ),
    "jeeves": (
        "The Windows installer for Jeeves, the central service that runs the work queue, webhooks, "
        "and the web console at /jeeves. Install it on the hub machine that serves this site, "
        "not on the worker machines."
    ),
    "priority-agent": (
        "The Windows program for Priority Agent. Download the latest build and run it on the PC "
        "where you do that work with Priority forms, reports, and related tools."
    ),
    "plan-agent": (
        "The Windows installer for Plan Agent from skills-visionary. The download appears when "
        "a non-draft plan-v release is published."
    ),
    "jeeves-agent": (
        "The Windows desktop program for the Jeeves Agent MCP host. Download JeevesAgent.exe from "
        "jeeves-mcp when a release publishes it, and run it on the PC where you operate Jeeves."
    ),
    "airc": (
        "The Windows installer for airc, a remote console for operating fleet machines over the network. "
        "Install it on the machines that need that console."
    ),
}

CARD_MARKS = {
    "bob": "/downloads/assets/bob-ear.ico",
    "jeeves": "/downloads/assets/jeeves-butler.ico",
    "priority-agent": "/downloads/assets/priority-agent.ico",
    "plan-agent": "/downloads/assets/plan-gantt.png",
    "jeeves-agent": "/downloads/assets/jeeves-agent.ico",
}


class _CardCopyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._product: str | None = None
        self._in_p = False
        self.paragraphs: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k: (v or "") for k, v in attrs}
        if tag == "article" and "card" in ad.get("class", "").split():
            self._product = ad.get("data-product") or None
        elif tag == "p" and self._product and not ad.get("data-role"):
            self._in_p = True
            self._buf = ""

    def handle_data(self, data: str) -> None:
        if self._in_p:
            self._buf += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._in_p and self._product:
            text = " ".join(self._buf.split())
            if text:
                self.paragraphs[self._product] = text
            self._in_p = False
        elif tag == "article":
            self._product = None


def _card_html(product: str, html: str) -> str:
    m = re.search(
        rf'<article\s+class="card"\s+data-product="{re.escape(product)}">(.*?)</article>',
        html,
        re.S,
    )
    assert m, product
    return m.group(1)


def test_download_cards_copy_and_button_row():
    html = INDEX.read_text(encoding="utf-8")
    assert 'data-product="jeeves-agent"' in html
    assert 'src="/downloads/jeeves-agent.js"' in html
    agent_at = html.index('data-product="jeeves-agent"')
    airc_at = html.index('data-product="airc"')
    assert agent_at < airc_at

    parser = _CardCopyParser()
    parser.feed(html)
    for product, expected in DOWNLOAD_CARD_COPY.items():
        assert parser.paragraphs.get(product) == expected, product

    for product, mark in CARD_MARKS.items():
        card = _card_html(product, html)
        assert mark in card, product

    for product in DOWNLOAD_CARD_COPY:
        card = _card_html(product, html)
        assert 'class="card-actions"' in card, product
        actions = re.search(r'<div class="card-actions"[^>]*>(.*?)</div>', card, re.S)
        assert actions, product
        body = actions.group(1)
        if product in ("bob", "jeeves", "airc"):
            assert "btn-gold" in body and 'data-role="msi"' in body
            assert "btn-ghost" in body and 'data-role="sha256"' in body
        assert "btn-ghost" in body and "Release notes" in body

    assert "btn btn-gold" in html and "markCardUnavailable" in html
    mark_fn = html.split("function markCardUnavailable", 1)[1].split("function markAllBobiverseUnavailable", 1)[0]
    assert "btn-gold" in mark_fn
    assert "btn-primary" not in mark_fn


def _run_jeeves_agent(node: str, tmp_path: Path, payload: list, name: str) -> dict:
    runner = tmp_path / name
    runner.write_text(
        """
const fs = require('fs');
const vm = require('vm');
const path = process.argv[2];
const payload = JSON.parse(process.argv[3]);
const js = fs.readFileSync(path, 'utf8');
const versionEl = { textContent: 'not yet released' };
const actionsEl = {
  children: [], firstChild: null,
  appendChild(c) { this.children.push(c); this.firstChild = this.children[0]; return c; },
  insertBefore(c, ref) {
    if (!ref || ref === this.firstChild) { this.children.unshift(c); this.firstChild = c; return c; }
    var i = this.children.indexOf(ref);
    if (i < 0) return this.appendChild(c);
    this.children.splice(i, 0, c);
    return c;
  },
  removeChild(c) {
    this.children = this.children.filter(function (x) { return x !== c; });
    this.firstChild = this.children[0] || null;
    return c;
  }
};
const card = {
  querySelector(sel) {
    if (sel.indexOf('version') !== -1) return versionEl;
    if (sel.indexOf('card-actions') !== -1 || sel.indexOf('.card-actions') !== -1) return actionsEl;
    if (sel.indexOf('release-notes') !== -1) {
      return { href: '', setAttribute() {}, getAttribute() { return 'release-notes'; } };
    }
    return null;
  }
};
function el() {
  return {
    className: '', href: '', textContent: '', attrs: {},
    setAttribute(k, v) { this.attrs[k] = v; },
    getAttribute(k) { return this.attrs[k]; }
  };
}
const ctx = {
  console: console,
  document: { createElement: el, querySelector() { return card; } },
  fetch() {
    return Promise.resolve({ ok: true, json() { return Promise.resolve(payload); } });
  }
};
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(js, ctx);
const api = ctx.BobiverseJeevesAgentDownloads;
if (!api) { console.error('missing export'); process.exit(2); }
api.refresh(card, ctx.fetch).then(function () {
  process.stdout.write(JSON.stringify({
    version: versionEl.textContent,
    hrefs: actionsEl.children.map(function (c) { return c.href; }),
    labels: actionsEl.children.map(function (c) { return c.textContent; }),
    roles: actionsEl.children.map(function (c) { return c.attrs['data-role']; })
  }));
}).catch(function (e) { console.error(e); process.exit(1); });
""",
        encoding="utf-8",
    )
    r = subprocess.run(
        [node, str(runner), str(JEEVES_AGENT_JS), json.dumps(payload)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_jeeves_agent_pick(tmp_path: Path):
    assert JEEVES_AGENT_JS.is_file()
    js = JEEVES_AGENT_JS.read_text(encoding="utf-8")
    assert "SimonBarnett/jeeves-mcp" in js
    assert "JeevesAgent" in js and "INSTALLER_RE" in js
    assert "innerHTML" not in js

    node = shutil.which("node")
    if not node:
        return

    payload = [
        {
            "tag_name": "v1.0.1",
            "draft": False,
            "prerelease": False,
            "name": "Jeeves Agent v1.0.1",
            "assets": [
                {"name": "JeevesAgent.exe"},
                {"name": "JeevesAgent.exe.sha256"},
            ],
        },
        {"tag_name": "v0.9.0", "draft": True, "prerelease": False, "assets": []},
    ]
    out = _run_jeeves_agent(node, tmp_path, payload, "ja.js")
    assert "Jeeves Agent" in out["version"] or out["version"] == "Jeeves Agent v1.0.1"
    assert any("JeevesAgent.exe" in h for h in out["hrefs"])
    assert any(h.endswith(".sha256") for h in out["hrefs"])
    assert "installer" in out["roles"]
    assert "sha256" in out["roles"]

    empty = _run_jeeves_agent(
        node,
        tmp_path,
        [{"tag_name": "v0.1.0", "draft": True, "prerelease": False, "assets": []}],
        "ja_empty.js",
    )
    assert empty["version"] == "not yet released"
    assert empty["hrefs"] == []