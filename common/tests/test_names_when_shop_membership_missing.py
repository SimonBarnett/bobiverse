"""Chair asks NAMES when a joined shop has never recorded membership."""
from __future__ import annotations

from types import SimpleNamespace

import bobreport
import irc_agent
import registered_machines as rm


def test_names_sent_when_shop_irc_nicks_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"flamingo"})
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "worker_list": [{"nick": "flamingo-cursor1", "state": "idle"}],
    }
    bobreport.save_digest(tmp_path, doc)
    sent: list[str] = []

    class Joined:
        def is_set(self):
            return True

    fake = SimpleNamespace(
        args=SimpleNamespace(chair=True),
        joined=Joined(),
        channels=["#flamingo"],
        send=lambda line: sent.append(line),
        _digest_home=lambda: tmp_path,
        _names_missing_at={},
    )
    irc_agent.Client._names_shops_missing_membership(fake)
    assert sent == ["NAMES #flamingo"]
    irc_agent.Client._names_shops_missing_membership(fake)
    assert sent == ["NAMES #flamingo"]
