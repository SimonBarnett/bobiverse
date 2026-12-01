"""Bob ear defaults to IRC-over-WebSocket on 443."""
from __future__ import annotations

import irc_ws_transport as ws


def test_default_wss_is_port_443():
    scheme, host, port, path = ws.validate_url("wss://wsirc.ntsa.uk")
    assert scheme == "wss"
    assert host == "wsirc.ntsa.uk"
    assert port == 443
    assert path == "/"


def test_ear_argparse_defaults_ws_url():
    import irc_agent

    text = open(irc_agent.__file__, encoding="utf-8").read()
    assert 'default=os.environ.get("BOB_IRC_WS_URL", "wss://wsirc.ntsa.uk")' in text
    assert "transport=wss" in text
