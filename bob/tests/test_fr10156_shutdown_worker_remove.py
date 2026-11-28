"""FR #10156: seat shutdown POSTs worker-remove without relying on chair IRC."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw

from test_bob_worker_020 import Rig


def test_fr10156_shutdown_calls_worker_remove(monkeypatch, tmp_path):
    posted: list[dict] = []

    def _capture(**kwargs):
        posted.append(dict(kwargs))
        return True

    monkeypatch.setattr(bw, "post_digest_worker_remove", _capture)
    rig = Rig(tmp_path / "run", irc=None, kind="grok")
    rig.sup.shutdown("agent-exited", bw.EXIT_OK)
    assert len(posted) == 1
    assert posted[0]["nick"] == rig.sup.nick
    assert posted[0]["machine"] == rig.sup.machine


def test_fr10156_shutdown_skips_remove_when_opted_out(monkeypatch, tmp_path):
    posted: list[dict] = []

    monkeypatch.setattr(
        bw,
        "post_digest_worker_remove",
        lambda **kwargs: posted.append(kwargs) or True,
    )
    rig = Rig(tmp_path / "run", irc=None, kind="grok")
    rig.sup.base_env = {"BOB_WORKER_NO_DIGEST_REMOVE": "1"}
    rig.sup.shutdown("irc-lost: drop", bw.EXIT_IRC_LOST)
    assert posted == []


def test_fr10156_shutdown_source_wires_remove_before_giveup():
    src = Path(bw.__file__).read_text(encoding="utf-8")
    shut = src.index("def shutdown(self, reason: str, code: int)")
    body = src[shut : shut + 2500]
    assert "_post_worker_remove_on_shutdown" in body
    assert "_giveup_on_console_closed_shutdown" in body
    assert body.index("_post_worker_remove_on_shutdown") < body.index(
        "_giveup_on_console_closed_shutdown"
    )