"""Ear Job Start / Job End / ACK set the digest with English job text only."""
from __future__ import annotations

import bobreport
import registered_machines


def test_job_start_and_end_payloads():
    start = bobreport.job_mark_worker_payload(
        "Job Start (marchhare-cloud1 SimonBarnett/bobiverse/#12 3 mins)"
    )
    assert start is not None
    assert start["nick"] == "marchhare-cloud1"
    assert start["state"] == "doing"
    assert start["work"] == (
        "FR SimonBarnett/bobiverse[#12]"
        "(https://github.com/SimonBarnett/bobiverse/issues/12)"
    )
    assert start["job_type"] == "FR"
    assert "progress" not in start["work"]
    end = bobreport.job_mark_worker_payload("Job End marchhare-cloud1 idle 9 mins")
    assert end is not None
    assert end["state"] == "idle"
    assert end["work"] == ""


def test_ack_sets_doing_and_strips_non_english():
    payload = bobreport.job_mark_worker_payload(
        "ACK FR SimonBarnett/bobiverse#44",
        "redqueen-cloud1",
    )
    assert payload is not None
    assert payload["state"] == "doing"
    assert payload["machine"] == "redqueen"
    assert payload["work"] == (
        "FR SimonBarnett/bobiverse[#44]"
        "(https://github.com/SimonBarnett/bobiverse/issues/44)"
    )
    assert payload["job_type"] == "FR"
    assert bobreport.clean_worker_work("progress 作业 done") == "done"


def test_publish_writes_local_digest(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo", "marchhare", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    monkeypatch.setattr(bobreport, "post_report_json", lambda *a, **k: 204)
    posted = bobreport.publish_seat_work(
        tmp_path,
        "flamingo-cloud2",
        "Job Start (flamingo-cloud2 SimonBarnett/bobiverse#7 0 mins)",
    )
    assert posted is not None
    doc = bobreport.load_digest(tmp_path)
    rows = doc["machines"]["flamingo"]["worker_list"]
    assert rows[0]["state"] == "doing"
    assert rows[0]["work"] == (
        "FR SimonBarnett/bobiverse[#7]"
        "(https://github.com/SimonBarnett/bobiverse/issues/7)"
    )
    assert rows[0]["job_type"] == "FR"
    assert "progress_phase" not in rows[0]
    bobreport.publish_seat_work(
        tmp_path, "flamingo-cloud2", "Job End flamingo-cloud2 idle 1 mins"
    )
    doc = bobreport.load_digest(tmp_path)
    row = doc["machines"]["flamingo"]["worker_list"][0]
    assert row["state"] == "idle"
    assert row["work"] == ""
    assert row["work_since"]
    assert "progress" not in row["work_since"]
    assert "T" in row["work_since"]
