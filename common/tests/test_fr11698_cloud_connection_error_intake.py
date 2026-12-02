"""FR #11698: cloud seat ConnectionError and GIVEUP reason= file intake by class."""
from __future__ import annotations

import json

import ear_cloud_workers as ecw


def test_cloud_intake_why_prefers_giveup_reason_token():
    line = "GIVEUP MRB SimonBarnett/bobiverse#11685 reason=ConnectionError"
    assert ecw.cloud_intake_why("GIVEUP", line) == "ConnectionError"


def test_cloud_intake_why_falls_back_to_exception_class():
    err = ConnectionError("irc closed")
    assert ecw.cloud_intake_why("agent_error", "irc closed", exc=err) == "ConnectionError"


def test_set_cloud_active_job_clear_removes_nick():
    ecw._set_cloud_active_job("marchhare-cloud2", "SimonBarnett/bobiverse#1")
    ecw._set_cloud_active_job("marchhare-cloud2", "")
    assert "marchhare-cloud2" not in ecw._CLOUD_ACTIVE_JOB


def test_giveup_connection_error_posts_intake_with_class_title(tmp_path):
    sent: dict[str, str] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = request.data.decode()
        return _Resp()

    detail = "GIVEUP MRB SimonBarnett/bobiverse#11685 reason=ConnectionError"
    ecw.report_agent_error(
        nick="marchhare-cloud2",
        job="SimonBarnett/bobiverse#11685",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = json.loads(sent["body"])
    assert payload["title"] == "cloud seat marchhare-cloud2 ConnectionError"
    assert "reason=ConnectionError" in payload["body"]
    assert "POST /bob/v1/intake" in payload["body"]


def test_active_job_tracker_and_connection_error_intake(tmp_path):
    sent: dict[str, str] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = request.data.decode()
        return _Resp()

    ecw._set_cloud_active_job("marchhare-cloud2", "SimonBarnett/bobiverse#11685")
    try:
        job = ecw._CLOUD_ACTIVE_JOB.get("marchhare-cloud2", "")
        ecw.report_agent_error(
            nick="marchhare-cloud2",
            job=job,
            reason="ConnectionError",
            detail="irc closed",
            install_root=tmp_path,
            log=lambda _line: None,
            opener=_open,
        )
        payload = json.loads(sent["body"])
        assert payload["title"] == "cloud seat marchhare-cloud2 ConnectionError"
    finally:
        ecw._set_cloud_active_job("marchhare-cloud2", "")