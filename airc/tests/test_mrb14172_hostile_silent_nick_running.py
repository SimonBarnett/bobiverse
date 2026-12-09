"""MRB #14172: pin Running-but-silent Airc recovery row in troubleshooting skill."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

TROUBLE = (
    ROOT
    / "airc"
    / ".grok"
    / "skills"
    / "bobiverse-airc-troubleshooting"
    / "SKILL.md"
)
LOG = ROOT / "common" / "docs" / "skill-harvest-log.md"


def test_mrb14172_silent_nick_row_before_network():
    text = TROUBLE.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    needle = "**Nick silent while the service is already running**"
    assert needle in text
    i = text.index(needle)
    assert "ERROR_SERVICE_ALREADY_RUNNING" in text[i : i + 1200]
    assert "wait until `STATE` is `STOPPED`" in text[i : i + 1200]
    assert "Do not delete the task before reading Last Result" in text[i : i + 1200]
    assert "FR #14171" in text[i : i + 1200]
    assert text.index(needle) < text.index("| NETWORK / NETWORK diag")


def test_mrb14172_harvest_log_section():
    text = LOG.read_text(encoding="utf-8")
    assert "## 2026-12-09 - Airc nick silent while the service is still running" in text
    assert "1056" in text or "already running" in text.lower()