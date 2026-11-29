"""worker ready IRC line waits until the first turn_ended."""
from __future__ import annotations

import threading

import bob_worker as bw


class _Irc:
    def __init__(self):
        self.shop = "#marchhare"
        self.said: list[str] = []

    def say(self, shop, line):
        self.said.append(f"{shop} {line}")
        return True


def _sup():
    sup = bw.Supervisor.__new__(bw.Supervisor)
    sup._lock = threading.Lock()
    sup.irc = _Irc()
    sup.log = lambda *_a, **_k: None
    return sup


def test_queue_does_not_say_before_turn_ended():
    sup = _sup()
    sup.queue_worker_ready_line("worker ready kind=grok model=grok-4.5 build=abc")
    assert sup.irc.said == []
    sup._announce_worker_ready_after_first_turn()
    assert sup.irc.said == [
        "#marchhare worker ready kind=grok model=grok-4.5 build=abc"
    ]
    sup._announce_worker_ready_after_first_turn()
    assert len(sup.irc.said) == 1


def test_turn_ended_before_queue_says_immediately():
    sup = _sup()
    sup._announce_worker_ready_after_first_turn()
    assert sup.irc.said == []
    sup.queue_worker_ready_line("worker ready kind=cursor model=x build=abc")
    assert len(sup.irc.said) == 1


def test_run_agent_does_not_say_worker_ready_at_launch():
    src = (bw.__file__)
    text = open(src, encoding="utf-8").read()
    chunk = text[text.find("def run_agent("):]
    assert "sup.queue_worker_ready_line(hello)" in chunk
    assert "hello deferred until first turn_ended" in chunk
    # The launch path must not PRIVMSG the ready line itself.
    assignable = chunk.find('elif getattr(sup, "_session_assignable", False):')
    assert assignable >= 0
    window = chunk[assignable:assignable + 900]
    assert "irc.say" not in window
    assert text.count("_announce_worker_ready_after_first_turn()") >= 3
