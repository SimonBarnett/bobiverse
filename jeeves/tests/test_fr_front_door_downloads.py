"""FR #14062 digest: webhook doc pages open with the same lead as home cards."""
from __future__ import annotations

import re
from html import unescape
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

HOME = REPO / "jeeves" / "www" / "irc-ntsa" / "index.html"
WEBHOOKS_DIR = REPO / "jeeves" / "www" / "irc-ntsa" / "docs" / "webhooks"
INDEX = WEBHOOKS_DIR / "index.html"

CARD_RE = re.compile(
    r'<article class="card">.*?<p>(.*?)</p>\s*<a class="btn[^"]*" href="(docs/webhooks/[^"]+)"',
    re.DOTALL,
)
REDIRECT_ALIASES = {
    "digest-local.html": "report.html",
    "models-validate.html": "models.html",
}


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

    index_html = INDEX.read_text(encoding="utf-8")
    index_open = _opening_lead_paragraph(index_html)
    assert index_open is not None
    assert _normalize_lead(index_open) == _normalize_lead(leads["index.html"])

    for href_name, doc_cell in _index_doc_cells(index_html):
        expected_inner = _lead_for_page(href_name, leads)
        assert _normalize_lead(doc_cell) == _normalize_lead(
            expected_inner
        ), f"index row for {href_name} doc column mismatch"