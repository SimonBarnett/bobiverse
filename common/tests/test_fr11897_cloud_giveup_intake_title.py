"""FR #11897: cloud-seat GIVEUP intake titles use reason= not the shop verb."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_cloud_intake_why_exit_1_from_giveup_line():
    line = "GIVEUP FR SimonBarnett/bobiverse#10554 reason=exit_1"
    assert ecw.cloud_intake_why("GIVEUP", line) == "exit_1"


def test_cloud_intake_why_agent_exit_from_giveup_line():
    line = "GIVEUP FR SimonBarnett/bobiverse#10030 reason=agent_exit"
    assert ecw.cloud_intake_why("GIVEUP", line) == "agent_exit"


def test_giveup_exit_1_posts_intake_with_class_title(tmp_path):
    sent: dict[str, object] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = json.loads(request.data.decode())
        return _Resp()

    detail = "GIVEUP FR SimonBarnett/bobiverse#10554 reason=exit_1"
    ecw.report_agent_error(
        nick="redqueen-cloud2",
        job="SimonBarnett/bobiverse#10554",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat redqueen-cloud2 exit_1"
    assert payload["idempotency_key"].endswith(":exit_1")
    assert "reason=exit_1" in payload["body"]


def test_giveup_mrb_exit_1_matches_issue_10567_class(tmp_path):
    """Harvest lesson MRB #10567; ear still titles by reason= class."""
    sent: dict[str, object] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = json.loads(request.data.decode())
        return _Resp()

    detail = "GIVEUP MRB SimonBarnett/bobiverse#10567 reason=exit_1"
    ecw.report_agent_error(
        nick="redqueen-cloud2",
        job="SimonBarnett/bobiverse#10567",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat redqueen-cloud2 exit_1"