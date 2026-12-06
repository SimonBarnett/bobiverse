"""MRB #11533: _git_bored replays assign/ACK before sticky clear (harvest lesson)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import bobreport
import gitclaim
import irc_agent
import jeeves_locks
import registered_machines as rm
import pytest

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common/.grok/skills/harvest/SKILL.md"
NEEDLE = (
    "seat_pending_offer and accepted_job_for_seat before release_sticky_offer_on_bored"
)
REPO = "SimonBarnett/bobiverse"
SEAT = "flamingo-cursor1-11533"
SHOP = "#flamingo"


class FakeChair:
    def __init__(self, home: Path):
        self.args = SimpleNamespace(chair=True)
        self.home = home
        self.live_nick = "Jeeves"
        self.channels = ["#bobiverse", SHOP]
        self.said: list[tuple[str, str]] = []

    def _digest_home(self):
        return self.home

    def _workers(self):
        return SimpleNamespace(on_done=lambda *a: None, on_offer=lambda *a: None)

    def _git_say(self, target: str, text: str) -> None:
        self.said.append((target, text))

    _git_bored_chair = irc_agent.Client._git_bored_chair


def _job(num: int, task: str = "FR") -> dict:
    return {
        "repo": REPO,
        "task": task,
        "id": f"#{num}",
        "seq": num,
        "ts": "2026-12-06T22:00:00Z",
        "line": f"{task} {REPO}#{num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "title": "work",
        "state": "open",
    }


@pytest.fixture(autouse=True)
def _inproc_locks(monkeypatch, tmp_path):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    jeeves_locks.disable_inproc_locks()
    jeeves_locks.enable_inproc_locks()
    yield
    jeeves_locks.disable_inproc_locks()


@pytest.fixture
def chair(tmp_path, monkeypatch):
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", SHOP])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    c = FakeChair(tmp_path)
    monkeypatch.setattr(irc_agent, "info", lambda m: None)
    return c


def test_mrb11533_harvest_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text


@pytest.mark.parametrize(
    "pending_job,accepted_job,expect_job_num",
    [
        (_job(11533), _job(11534), 11533),
        (None, _job(11535), 11535),
    ],
    ids=["pending-wins", "accepted-replay"],
)
def test_mrb11533_git_bored_pending_accepted_before_sticky(
    chair, monkeypatch, pending_job, accepted_job, expect_job_num
):
    """Queue-backed !bored replays pending/accepted before sticky or bored_gate."""
    calls: list[str] = []
    now = 1_734_000_000.0

    _orig_pending = gitclaim.seat_pending_offer
    _orig_accepted = gitclaim.accepted_job_for_seat
    _orig_sticky = gitclaim.release_sticky_offer_on_bored
    _orig_gate = gitclaim.bored_gate

    def _track(name):
        def _inner(fn):
            def _wrapped(*args, **kwargs):
                calls.append(name)
                return fn(*args, **kwargs)

            return _wrapped

        return _inner

    def pending_stub(home, nick, now=None):
        calls.append("seat_pending_offer")
        return pending_job

    def accepted_stub(home, nick):
        calls.append("accepted_job_for_seat")
        return accepted_job

    monkeypatch.setattr(gitclaim, "seat_pending_offer", pending_stub)
    monkeypatch.setattr(gitclaim, "accepted_job_for_seat", accepted_stub)
    monkeypatch.setattr(
        gitclaim,
        "release_sticky_offer_on_bored",
        _track("release_sticky_offer_on_bored")(_orig_sticky),
    )
    monkeypatch.setattr(gitclaim, "bored_gate", _track("bored_gate")(_orig_gate))
    monkeypatch.setattr(gitclaim, "clear_orphan_digest_mrb_doing", lambda *a, **k: 0)
    monkeypatch.setattr(gitclaim, "clear_seat_out_of_fuel", lambda *a, **k: False)
    monkeypatch.setattr(gitclaim, "release_duplicate_done_hold", lambda *a, **k: "")
    monkeypatch.setattr(gitclaim, "release_idle_digest_accepted", lambda *a, **k: "")

    chair._git_bored_chair(SEAT, SHOP, now)

    assert chair.said
    assert f"#{expect_job_num}" in chair.said[0][1]
    assert "seat_pending_offer" in calls
    if pending_job is not None:
        assert "accepted_job_for_seat" not in calls
    else:
        assert "accepted_job_for_seat" in calls
    assert "release_sticky_offer_on_bored" not in calls
    assert "bored_gate" not in calls
    pending_i = calls.index("seat_pending_offer")
    if "accepted_job_for_seat" in calls:
        sticky_i = calls.index("release_sticky_offer_on_bored") if "release_sticky_offer_on_bored" in calls else 10**9
        assert pending_i < calls.index("accepted_job_for_seat")
        assert calls.index("accepted_job_for_seat") < sticky_i