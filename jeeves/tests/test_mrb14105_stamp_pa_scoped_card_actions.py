"""MRB #14105: Stamp-PriorityAgentDownloads targets priority-agent card-actions only (FR #14067)."""

from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SCRIPT = REPO / "jeeves" / "scripts" / "Stamp-PriorityAgentDownloads.ps1"


def test_stamp_pa_scopes_card_actions_to_priority_agent_article():
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'data-product="priority-agent"' in src
    idx = src.index('data-product="priority-agent"')
    tail = src[idx : idx + 1200]
    assert "paStart" in tail or "Substring($paStart)" in src or "$paStart" in src
    assert "card-actions" in tail
    assert 'data-role="assets"' not in src