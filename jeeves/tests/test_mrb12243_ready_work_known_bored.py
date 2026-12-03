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
    needle = "gitlocal_offer_enabled() and gitclaim.ready_work_known()"
    assert needle in text
    i = text.find("def _git_bored_chair")
    only_i = text.find("only_key = None", i)
    needle_i = text.find(needle, i)
    assert i > 0 and only_i > 0 and needle_i > only_i