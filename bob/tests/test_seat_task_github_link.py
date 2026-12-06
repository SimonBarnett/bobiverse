"""Ear digest work is TASK owner/repo[#n](github url). Cloud seats are cursor."""
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
sys.path.insert(0, str(_SCRIPTS))

import bobreport  # noqa: E402


def test_ack_links_issue_and_pull_and_marks_cursor():
    fr = bobreport.job_mark_worker_payload(
        "ACK FR SimonBarnett/bobiverse#11105", "flamingo-cloud1"
    )
    assert fr is not None
    assert fr["state"] == "doing"
    assert fr["kind"] == "cursor"
    assert fr["work"] == (
        "FR SimonBarnett/bobiverse[#11105]"
        "(https://github.com/SimonBarnett/bobiverse/issues/11105)"
    )
    assert fr["job_type"] == "FR"
    assert "progress" not in fr["work"]
    assert fr["stamp_work_since"] is True
    assert fr["clear_progress"] is True

    mrb = bobreport.job_mark_worker_payload(
        "ACK MRB SimonBarnett/bobiverse#11014", "marchhare-cloud2"
    )
    assert mrb["work"].startswith("MRB ")
    assert "/pull/11014)" in mrb["work"]

    fix = bobreport.shop_task_work("FIX", "SimonBarnett/bobiverse", "9")
    assert "/pull/9)" in fix
    uat = bobreport.shop_task_work("UAT", "SimonBarnett/bobiverse", "3")
    assert uat.startswith("UAT ")
    assert "/issues/3)" in uat


def test_job_end_is_idle_without_progress():
    row = bobreport.job_mark_worker_payload(
        "Job End flamingo-cloud1 idle 4 mins", ""
    )
    assert row["state"] == "idle"
    assert row["work"] == ""
    assert row["kind"] == "cursor"
    assert row["stamp_work_since"] is True
