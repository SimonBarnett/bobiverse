"""FR #14062 digest: bob.ntsa.uk front door (home, downloads, webhooks).

Pins for child FRs #14063, #14064, #14065 share this module.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from repo_layout import REPO

ROOT = REPO
WWW = REPO / "jeeves" / "www" / "irc-ntsa"
HOME = WWW / "index.html"
SITE_CSS = WWW / "site.css"
BOB_DOCS = WWW / "docs" / "bob" / "index.html"
JEEVES_DOCS = WWW / "docs" / "jeeves" / "index.html"
WEBHOOKS_DIR = WWW / "docs" / "webhooks"
WEBHOOKS_INDEX = WEBHOOKS_DIR / "index.html"
DOWNLOADS = WWW / "downloads"
INDEX = DOWNLOADS / "index.html"
JEEVES_AGENT_JS = DOWNLOADS / "jeeves-agent.js"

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

CARD_RE = re.compile(
    r'<article class="card">.*?<p>(.*?)</p>\s*<a class="btn[^"]*" href="(docs/webhooks/[^"]+)"',
    re.DOTALL,
)
REDIRECT_ALIASES = {
    "digest-local.html": "report.html",
    "models-validate.html": "models.html",
}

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
        "The Windows installer for Plan Agent. The download appears when "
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
        assert 'class="git-mark"' in html or "class='git-mark'" in html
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
    marker = "margin-top:2rem"
    return html[html.index(marker) :]


def _index_html_from_git(revisions: tuple[str, ...] = ("origin/main", "main", "HEAD")) -> str:
    """Read committed home index.html; shallow CI checkouts often lack origin/main."""
    git_path = "jeeves/www/irc-ntsa/index.html"
    last_err: subprocess.CalledProcessError | None = None
    for rev in revisions:
        try:
            return subprocess.check_output(
                ["git", "show", f"{rev}:{git_path}"],
                cwd=ROOT,
                encoding="utf-8",
                stderr=subprocess.PIPE,
            )
        except subprocess.CalledProcessError as exc:
            last_err = exc
    raise AssertionError(
        f"could not git show {git_path} at {revisions!r}: exit {last_err.returncode if last_err else '?'}"
    )


def test_mrb14066_webhook_cards_locked_and_mcp_paths():
    """MRB #14066: webhook card copy unchanged; MCP hosts use /mcp where required."""
    html = HOME.read_text(encoding="utf-8")
    main_html = _index_html_from_git().replace("\r\n", "\n")
    assert _webhook_tail(html.replace("\r\n", "\n")) == _webhook_tail(main_html)

    assert 'href="https://bob-agent.ntsa.uk/mcp"' in html
    assert 'href="https://jeeves.ntsa.uk/mcp"' in html
    assert 'href="https://mcp.ntsa.uk"' in html
    assert 'href="https://plan.ntsa.uk"' in html


def _normalize_lead(html_fragment: str) -> str:
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html_fragment))).strip()
    return text


def home_card_leads() -> dict[str, str]:
    home = HOME.read_text(encoding="utf-8")
    marker = "<h2>Webhooks &amp; API</h2>"
    start = home.index(marker)
    section = home[start:]
    out: dict[str, str] = {}
    for inner, href in CARD_RE.findall(section):
        name = Path(href).name
        out[name] = inner.strip()
    assert "index.html" in out, "home must link webhook index card"
    return out


def _lead_for_page(name: str, leads: dict[str, str]) -> str:
    target = REDIRECT_ALIASES.get(name, name)
    assert target in leads, f"no home card for {name} (-> {target})"
    return leads[target]


def _opening_lead_paragraph(html: str) -> str | None:
    m = re.search(
        r"</header>\s*<p(?![^>]*class=\"nav\")(?![^>]*class=\"meta\")[^>]*>(.*?)</p>",
        html,
        re.DOTALL,
    )
    if m:
        return m.group(1).strip()
    m = re.search(r"<body>\s*<p(?![^>]*class=\"nav\")[^>]*>(.*?)</p>", html, re.DOTALL)
    if m:
        return m.group(1).strip()
    return None


def _index_doc_cells(html: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for row in re.finditer(r"<tr>.*?</tr>", html, re.DOTALL):
        chunk = row.group(0)
        if "<th>" in chunk:
            continue
        href_m = re.search(r'<a href="([^"]+\.html)"', chunk)
        if not href_m:
            continue
        tds = re.findall(r"<td>(.*?)</td>", chunk, re.DOTALL)
        if not tds:
            continue
        doc_cell = tds[-1]
        rows.append((Path(href_m.group(1)).name, doc_cell.strip()))
    return rows


def test_webhook_leads():
    leads = home_card_leads()
    skip = {"index.html"}
    for path in sorted(WEBHOOKS_DIR.glob("*.html")):
        if path.name in skip:
            continue
        expected_inner = _lead_for_page(path.name, leads)
        html = path.read_text(encoding="utf-8")
        opening = _opening_lead_paragraph(html)
        assert opening is not None, f"{path.name} missing opening lead <p>"
        assert _normalize_lead(opening) == _normalize_lead(
            expected_inner
        ), f"{path.name} lead does not match home card"

    index_html = WEBHOOKS_INDEX.read_text(encoding="utf-8")
    index_open = _opening_lead_paragraph(index_html)
    assert index_open is not None
    assert _normalize_lead(index_open) == _normalize_lead(leads["index.html"])

    for href_name, doc_cell in _index_doc_cells(index_html):
        expected_inner = _lead_for_page(href_name, leads)
        assert _normalize_lead(doc_cell) == _normalize_lead(
            expected_inner
        ), f"index row for {href_name} doc column mismatch"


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


def test_mrb14067_no_legacy_assets_role_in_downloads_html():
    """Hostile pin: card-actions replaced data-role=assets on all download cards."""
    html = INDEX.read_text(encoding="utf-8")
    assert 'data-role="assets"' not in html
    for product in DOWNLOAD_CARD_COPY:
        card = _card_html(product, html)
        assert 'data-role="card-actions"' in card or 'class="card-actions"' in card