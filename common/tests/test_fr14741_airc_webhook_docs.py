"""FIX #14741: airc kind DocEntry matches bobairc contract and operator docs."""
from __future__ import annotations

from pathlib import Path

import bob_webhook_docs as docs

REPO = Path(__file__).resolve().parents[2]


def _airc_entry() -> docs.DocEntry:
    by_slug = {e.slug: e for e in docs.inbound_entries()}
    assert "airc-kind-post" in by_slug
    return by_slug["airc-kind-post"]


def test_fr14741_airc_doc_entry_matches_bobairc_storage_and_fields():
    e = _airc_entry()
    assert "database airc" in e.purpose.lower()
    assert "git database" not in e.purpose.lower()
    assert "send_id" in e.request_schema
    assert "send_id" in e.example_request
    assert "stack" in e.request_schema.lower()
    assert "200" in e.status_codes and "400" not in e.status_codes
    assert "inspect error" in e.status_codes.lower()
    assert "FR #14734" in e.reachability
    assert "bobairc.py" in e.source


def test_fr14741_webhooks_md_and_html_twin_send_id_and_error_cap():
    md = (REPO / "jeeves" / "docs" / "webhooks.md").read_text(encoding="utf-8")
    assert "send_id" in md
    assert "64 characters" in md
    assert "bob_webhook_docs.py" in md

    page = REPO / "jeeves" / "www" / "irc-ntsa" / "docs" / "webhooks" / "airc-procedure.html"
    html = page.read_text(encoding="utf-8")
    assert "send_id" in html
    assert "DATABASE=airc" in html or "database airc" in html.lower()
    assert "64 characters" in html


def test_fr14741_bob_fr_doc_mentions_registry_and_handler():
    doc = (REPO / "bob" / "docs" / "feature-request-airc-webhook-routes-2026-12-14.md").read_text(
        encoding="utf-8"
    )
    assert "bobairc.py" in doc
    assert "bob_webhook_docs.py" in doc
    assert "64" in doc