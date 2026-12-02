"""A seat error is an intake issue, and Bob says that issue in the shop."""
from __future__ import annotations

import json

import ear_cloud_workers as ecw


def test_intake_number_is_announced_on_the_ear_outbox(tmp_path):
    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"number": 12241, "intake_id": "in_test"}).encode()

    def _open(request, timeout=0):
        return _Resp()

    ecw.report_agent_error(
        nick="marchhare-copilot1",
        job="-",
        reason="no_tokens_remaining",
        detail="remaining=0",
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    text = (tmp_path / "home" / "outbox.txt").read_text(encoding="utf-8")
    assert "PRIVMSG #marchhare :" in text
    assert "https://github.com/SimonBarnett/bobiverse/issues/12241" in text
    assert "no_tokens_remaining" in text
