"""FR #11620: shop !bored must answer on the IRC reader without waiting on git-claim.lock."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import bobreport
import gitclaim
import irc_agent
import jeeves_locks
import registered_machines as rm

REPO = "SimonBarnett/bobiverse"
# FR #13430 autoseeds fleet machines on tmp_path; use a roster id (not redqueen).
SEAT = "marchhare-11620"
SHOP = "#marchhare"


class FakeChair:
    def __init__(self, home: Path):
        self.args = SimpleNamespace(chair=True)
        self.home = home
        self.live_nick = "Jeeves"
        self.channels = ["#bobiverse", SHOP]
        self.said: list[tuple[str, str]] = []
        self.logs: list[str] = []
        self.joined = SimpleNamespace(is_set=lambda: True)

    def _digest_home(self):
        return self.home

    def _workers(self):
        return SimpleNamespace(
            on_done=lambda *a: None,
            on_offer=lambda *a: None,
        )

    def _git_say(self, target: str, text: str) -> None:
        self.said.append((target, text))

    _git_bored_chair = irc_agent.Client._git_bored_chair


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

    def _no_gitlocal_http():
        raise AssertionError("queue-backed !bored must not call fetch_gitlocal_work")

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", _no_gitlocal_http)
    monkeypatch.setattr(irc_agent, "info", lambda m: c.logs.append(m))
    return c


def _queue(home: Path, rows: list[dict]) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": rows, "accepted": [], "done": [], "workers": {}},
    )


def _fr(num: int) -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": num,
        "ts": "2026-12-01T10:00:01Z",
        "line": f"FR {REPO}#{num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "title": "work",
        "state": "open",
        "event": "issues",
    }


def test_fr11620_irc_bored_uses_reader_try_lock():
    import inspect

    src = inspect.getsource(irc_agent.Client._git_bored)
    assert "bored_reader_try_lock" in src
    chair_src = inspect.getsource(irc_agent.Client._git_bored_chair)
    assert "_refresh_ledger" not in chair_src
    assert "prepare_gitlocal_offer_key" not in chair_src


def test_fr11620_offer_focus_top_lock_busy_under_contention(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    _queue(home, [_fr(11620)])
    held = threading.Event()
    release = threading.Event()
    outcome: list[tuple[str, object]] = []

    def holder():
        with gitclaim._lock(home):
            held.set()
            release.wait(5.0)

    t = threading.Thread(target=holder, daemon=True)
    t.start()
    assert held.wait(2.0)
    with gitclaim.bored_reader_try_lock():
        outcome.append(gitclaim.offer_focus_top(home, SEAT, SHOP))
    release.set()
    t.join(timeout=3.0)
    status, job = outcome[0]
    assert status == "lock_busy"
    assert job is None


def test_fr11620_bored_replies_while_inproc_lock_held(chair, tmp_path):
    held = threading.Event()
    release = threading.Event()

    def holder():
        with gitclaim._lock(chair.home):
            held.set()
            release.wait(5.0)

    t = threading.Thread(target=holder, daemon=True)
    t.start()
    assert held.wait(2.0), "lock holder did not start"
    _queue(chair.home, [_fr(1)])
    t0 = time.time()
    with gitclaim.bored_reader_try_lock():
        chair._git_bored_chair(SEAT, SHOP, time.time())
    elapsed = time.time() - t0
    release.set()
    t.join(timeout=3.0)
    assert elapsed < 1.5, "bored path waited on the queue lock"
    assert chair.said, "expected a shop PRIVMSG"
    assert any("nothing queued" in line for _, line in chair.said)
    assert any("lock-contention" in x for x in chair.logs)


def test_fr11620_bored_still_offers_when_lock_free(chair):
    _queue(chair.home, [_fr(2)])
    chair._git_bored_chair(SEAT, SHOP, time.time())
    assert len(chair.said) == 1
    assert "FR" in chair.said[0][1]
    assert "nothing queued" not in chair.said[0][1]