"""Bob cloud seats must follow the ear's resolved --ws-url, not a stale BOB_IRC_WS_URL env."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw
import irc_agent


def test_start_from_ear_syncs_ws_url_into_child_env():
    text = inspect.getsource(ecw.start_from_ear)
    assert 'getattr(args, "ws_url"' in text
    assert 'e["BOB_IRC_WS_URL"]' in text
    assert 'e.pop("BOB_IRC_WS_URL", None)' in text


def test_ear_connect_tls_clears_stale_ws_env():
    text = inspect.getsource(irc_agent.Client.connect)
    assert 'os.environ.pop("BOB_IRC_WS_URL", None)' in text


def test_run_one_seat_uses_ws_env_when_set():
    text = inspect.getsource(ecw.run_one_seat)
    assert 'os.environ.get("BOB_IRC_WS_URL")' in text
    assert "irc_ws_transport" in text