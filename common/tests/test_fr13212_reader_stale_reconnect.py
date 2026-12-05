"""FR #13212: chair reader-stale reconnects in-process; no os._exit(75)."""
from __future__ import annotations

import inspect

import irc_agent


def test_fr13212_reader_stale_uses_recv_idle_reconnect_not_exit_75():
    src = inspect.getsource(irc_agent.Client.session)
    assert "INFO reader-stale reconnect" in src
    assert "recv_idle_reconnect" in src
    # Hard process exit must not remain as an executable call.
    assert "os._exit(75)" not in src.replace(
        "# os._exit(75) made NSSM AppThrottle Pause thrash overnight.", ""
    )
