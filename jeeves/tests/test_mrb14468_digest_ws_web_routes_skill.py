"""MRB #14468: bobiverse-jeeves-agent-web-routes documents digest WS IIS path."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SKILL = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-web-routes"
    / "SKILL.md"
)

LESSON = (
    "BobReportWebhook matches only `bob/v1/report`, so `/bob/v1/report/ws` 404s at IIS "
    "until owned rule BobReportWsWebhook rewrites it"
)


def _skill_text() -> str:
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "BOM in skill"
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    assert text.endswith("\n"), "skill must end with newline"
    return text


def test_mrb14468_route_table_lists_digest_ws():
    t = _skill_text()
    assert "| `/bob/v1/report/ws` | BobReportWsWebhook (FR #14466) |" in t
    assert "101 Switching Protocols; digest WS" in t


def test_mrb14468_harvest_lesson_contiguous():
    t = _skill_text()
    assert "## Harvested lessons (intake)" in t
    assert LESSON in t
    assert "<!-- harvest-lessons-eof -->" in t