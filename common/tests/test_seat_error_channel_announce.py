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


def test_post_accept_failure_logs_model_stdout(tmp_path):
    sent: dict[str, str] = {}
    logged: list[str] = []

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def _open(request, timeout=0):
        sent["body"] = request.data.decode()
        return _Resp()

    ecw.report_agent_error(
        nick="marchhare-cloud1",
        job="SimonBarnett/bobiverse#1",
        reason="GIVEUP",
        detail="GIVEUP FR SimonBarnett/bobiverse#1 reason=exit_1",
        install_root=tmp_path,
        log=logged.append,
        opener=_open,
        stdout="model said the build failed\n",
    )
    assert "model said the build failed" in sent["body"]
    assert any("model-stdout" in line and "model said the build failed" in line for line in logged)
