"""MRB #11533: _git_bored replays assign/ACK before sticky clear (harvest lesson)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRC = ROOT / "common/scripts/irc_agent.py"
HARVEST = ROOT / "common/.grok/skills/harvest/SKILL.md"
NEEDLE = (
    "seat_pending_offer and accepted_job_for_seat before release_sticky_offer_on_bored"
)


def test_mrb11533_harvest_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text


def test_mrb11533_git_bored_pending_accepted_before_sticky():
    text = IRC.read_text(encoding="utf-8")
    i = text.find("def _git_bored_chair")
    assert i > 0
    chunk = text[i : i + 12000]
    order = [
        chunk.find("seat_pending_offer"),
        chunk.find("accepted_job_for_seat"),
        chunk.find("release_sticky_offer_on_bored"),
        chunk.find("bored_gate("),
    ]
    assert all(x >= 0 for x in order)
    assert order == sorted(order)