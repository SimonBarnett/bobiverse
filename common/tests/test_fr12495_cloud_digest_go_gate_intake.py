"""FR #12495: digest go-gate GIVEUP prose files intake class digest_go_gate_only."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_cloud_intake_why_digest_go_gate_prose():
    line = "GIVEUP FR SimonBarnett/bobiverse#9143 digest go-gate only"
    assert ecw.cloud_intake_why("GIVEUP", line) == "digest_go_gate_only"


def test_normalize_giveup_reason_digest_go_gate():
    line = "GIVEUP FR SimonBarnett/bobiverse#9143 digest go-gate only"
    assert (
        ecw.normalize_giveup_reason(line)
        == "GIVEUP FR SimonBarnett/bobiverse#9143 reason=digest_go_gate_only"
    )


def test_digest_go_gate_posts_intake_with_class_title(tmp_path):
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

    detail = "GIVEUP FR SimonBarnett/bobiverse#9143 digest go-gate only"
    ecw.report_agent_error(
        nick="flamingo-cloud1",
        job="SimonBarnett/bobiverse#9143",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat flamingo-cloud1 digest_go_gate_only"
    assert payload["title"] != "cloud seat flamingo-cloud1 giveup_no_reason"
    assert payload["idempotency_key"].endswith(":digest_go_gate_only")
    assert "fix: the ear raises digest_go_gate_only with POST /bob/v1/intake" in payload["body"]