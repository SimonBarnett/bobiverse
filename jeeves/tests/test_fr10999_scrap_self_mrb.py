"""FR #10999: chair self-MRB / PID inherit gates removed."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS = _REPO_ROOT / "common" / "scripts"
MON = _REPO_ROOT / "jeeves" / "tools" / "monitor"
for p in (str(_SCRIPTS), str(MON)):
    if p not in sys.path:
        sys.path.insert(0, p)

import gitclaim  # noqa: E402
import intervene_assign as ia  # noqa: E402


def test_fr10999_author_mrb_not_blocked_by_review_gate():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "id": "#1",
        "author_seat": "flamingo-100",
        "implementer_seat": "flamingo-100",
    }
    live = {"flamingo-100", "redqueen-1"}
    assert gitclaim.review_blocked_for_author(row, "flamingo-100", live) is False
    assert gitclaim.mrb_blocked_for_author(row, "flamingo-100", live) is False


def test_fr10999_nick_inherits_dead_seat_removed():
    assert not hasattr(gitclaim, "nick_inherits_dead_seat")


def test_fr10999_empty_offer_stats_no_self_mrb_counter(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    q = home / "queue.json"
    q.write_text(
        """{
  "v": 1,
  "unaccepted": [{
    "repo": "SimonBarnett/bobiverse",
    "task": "MRB",
    "id": "#9",
    "author_seat": "flamingo-50"
  }],
  "accepted": [],
  "done": []
}""",
        encoding="utf-8",
    )
    monkeypatch.setattr(gitclaim, "queue_path", lambda h: q)
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {"flamingo-50"})
    monkeypatch.setattr(gitclaim, "free_seat_nicks", lambda h, live: {"flamingo-50"})
    monkeypatch.setattr(gitclaim, "ledger_load", lambda h: {})
    stats = gitclaim.summarize_empty_offer(home, "flamingo-50")
    assert int(stats.get("self_mrb") or 0) == 0
    assert int(stats.get("offerable") or 0) >= 1
    detail = gitclaim.format_empty_offer_detail("flamingo-50", stats)
    assert "self_mrb" not in detail


def test_fr10999_intervene_assign_offers_self_mrb(tmp_path):
    report = {
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-99", "pid": 99, "state": "idle"},
        ],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#42",
                "author_seat": "flamingo-99",
                "mergeable": True,
            }
        ],
        "offerable_for_live_seats": 1,
    }
    outbox = tmp_path / "outbox.txt"
    payload = ia.intervene_from_report(
        report,
        outbox=outbox,
        dry_run=True,
        pace_s=0,
        offerable_fn=lambda row, nick: True,
    )
    assert payload["planned"]
    assert payload["planned"][0]["nick"] == "flamingo-99"