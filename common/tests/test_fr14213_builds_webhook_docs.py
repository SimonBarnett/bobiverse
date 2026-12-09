"""FR #14213: document allow-listed PUT/PATCH/POST/DELETE /bob/v1/builds."""
from __future__ import annotations

from pathlib import Path

import bob_webhook_docs as docs

REPO = Path(__file__).resolve().parents[2]


def test_fr14213_webhooks_md_documents_builds_writes():
    md = (REPO / "jeeves" / "docs" / "webhooks.md").read_text(encoding="utf-8")
    assert "/bob/v1/builds" in md
    for verb in ("GET", "PUT", "PATCH", "POST", "DELETE"):
        assert verb in md, f"missing {verb} in webhooks.md"
    assert "BOB_REPORT_ALLOW" in md
    lower = md.lower()
    assert "allow-list" in lower or "allowlist" in lower


def test_fr14213_builds_doc_entries_cover_writes():
    by_slug = {e.slug: e for e in docs.all_entries() if e.slug.startswith("builds")}
    assert "builds-get" in by_slug
    assert "builds-write" in by_slug
    write = by_slug["builds-write"]
    assert "PUT" in write.method and "DELETE" in write.method
    assert "BOB_REPORT_ALLOW" in write.auth
    assert "builds_catalog.py" in write.source


def test_fr14213_builds_html_documents_writes():
    page = REPO / "jeeves" / "www" / "irc-ntsa" / "docs" / "webhooks" / "builds.html"
    html = page.read_text(encoding="utf-8")
    for verb in ("PUT", "PATCH", "POST", "DELETE"):
        assert verb in html, f"missing {verb} in builds.html"
    assert "BOB_REPORT_ALLOW" in html
    assert "allow-list" in html.lower() or "allowlist" in html.lower()


def test_fr14213_home_card_lists_builds_writes():
    home = (REPO / "jeeves" / "www" / "irc-ntsa" / "index.html").read_text(encoding="utf-8")
    assert "/bob/v1/builds" in home
    assert "PUT" in home or "PATCH" in home