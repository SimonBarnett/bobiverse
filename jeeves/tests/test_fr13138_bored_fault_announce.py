"""FR #13138: lock-contention and socket-closed are said once in #bobiverse."""
from __future__ import annotations

from types import SimpleNamespace

import irc_agent


class _Chair:
    def __init__(self) -> None:
        self.said: list[tuple[str, str]] = []
        self.args = SimpleNamespace(chair=True)

    def _git_say(self, target: str, text: str) -> None:
        self.said.append((target, text))


def test_lock_contention_is_announced_once() -> None:
    chair = _Chair()
    irc_agent.Client._note_chair_fault(chair, "lock-contention", "nick=marchhare-copilot2")
    irc_agent.Client._note_chair_fault(chair, "lock-contention", "nick=marchhare-copilot2")
    assert chair.said == [("#bobiverse", "Jeeves lock-contention nick=marchhare-copilot2")]


def test_socket_closed_waits_for_channel_sync() -> None:
    chair = _Chair()
    irc_agent.Client._note_chair_fault(chair, "socket-closed", "OSError")
    assert chair.said == []
    irc_agent.Client._flush_pending_fault(chair)
    assert chair.said == [("#bobiverse", "Jeeves socket-closed OSError")]
