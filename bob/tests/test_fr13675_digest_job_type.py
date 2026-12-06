"""FR #13675: ear digest keeps FR distinct from MRB/FIX/UAT (not collapsed to PR)."""
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
sys.path.insert(0, str(_SCRIPTS))

import bobreport  # noqa: E402


def test_digest_task_type_keeps_fr():
    assert bobreport.digest_task_type("FR") == "FR"
    assert bobreport.digest_task_type("mrb") == "MRB"
    assert bobreport.digest_task_type("PR") == "PR"


def test_shop_task_work_fr_links_issue_mrb_links_pull():
    fr = bobreport.shop_task_work("FR", "SimonBarnett/bobiverse", "13675")
    assert fr.startswith("FR ")
    assert "/issues/13675)" in fr
    mrb = bobreport.shop_task_work("MRB", "SimonBarnett/bobiverse", "13671")
    assert mrb.startswith("MRB ")
    assert "/pull/13671)" in mrb


def test_ack_fr_vs_mrb_job_type_on_worker_work():
    fr = bobreport.job_mark_worker_payload(
        "ACK FR SimonBarnett/bobiverse#13675", "redqueen-cursor1"
    )
    mrb = bobreport.job_mark_worker_payload(
        "ACK MRB SimonBarnett/bobiverse#13671", "redqueen-cursor1"
    )
    assert fr["job_type"] == "FR"
    assert mrb["job_type"] == "MRB"
    assert fr["work"].startswith("FR ")
    assert mrb["work"].startswith("MRB ")


def test_worker_list_coerce_keeps_job_type():
    rows = bobreport._coerce_worker_list(
        [
            {
                "nick": "redqueen-cursor1",
                "state": "doing",
                "work": "FR o/r[#1](https://github.com/o/r/issues/1)",
                "job_type": "FR",
            }
        ]
    )
    assert rows[0]["job_type"] == "FR"