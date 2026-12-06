"""MRB #12243: unloaded gitlocal hand-out must fall through to claim queue."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRC = ROOT / "common/scripts/irc_agent.py"
GIT = ROOT / "common/scripts/gitclaim.py"


def test_mrb12243_ready_work_known_exported():
    text = GIT.read_text(encoding="utf-8")
    assert "def ready_work_known()" in text
    assert "_ready_known = True" in text


def test_mrb12243_bored_fallthrough_when_ready_not_known():
    text = IRC.read_text(encoding="utf-8")
    i = text.find("def _git_bored(")
    assert i > 0
    chunk = text[i : i + 3500]
    assert "ready_work_known()" in chunk
    assert "ready-unloaded nick" in chunk
    bored_chair = chunk.find("_git_bored_chair")
    known_check = chunk.find("if gitclaim.ready_work_known():")
    assert known_check >= 0 and bored_chair >= 0
    assert "bored_reader_try_lock" in chunk


def test_mrb12243_chair_gitlocal_only_when_ready_known():
    text = IRC.read_text(encoding="utf-8")
    i = text.find("def _git_bored_chair")
    j = text.find("def _refresh_ledger", i)
    chair = text[i:j] if i > 0 and j > i else ""
    assert i > 0 and chair
    # FR #12337: prefetched gitlocal is selected in _git_bored, not the queue reader.
    assert "prepare_gitlocal_offer_key" not in chair
    assert "gitlocal_offer_enabled()" not in chair