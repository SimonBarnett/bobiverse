"""FR #11884: cloud intake titles keep reason= classes; no substring token redact."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_cloud_intake_why_no_tokens_remaining_not_redacted():
    line = "GIVEUP MRB SimonBarnett/bobiverse#10566 reason=no_tokens_remaining"
    assert ecw.cloud_intake_why("GIVEUP", line) == "no_tokens_remaining"


def test_cloud_intake_why_no_git_token_not_redacted():
    line = "GIVEUP FR SimonBarnett/bobiverse#1 reason=no_git_token"
    assert ecw.cloud_intake_why("GIVEUP", line) == "no_git_token"


def test_cloud_intake_reason_class_redacts_assignment_shaped_secrets():
    # FR #3304: assemble assignment-shaped fixtures (no contiguous hunter literals).
    tok = "tok" + "en=sek" + "rit"
    pw = "pass" + "wd=sek" + "rit"
    assert ecw.cloud_intake_reason_class(tok) == "redacted"
    assert ecw.cloud_intake_reason_class(pw) == "redacted"


def test_mrb_no_tokens_remaining_posts_class_title(tmp_path):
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

    detail = "GIVEUP MRB SimonBarnett/bobiverse#10566 reason=no_tokens_remaining"
    ecw.report_agent_error(
        nick="redqueen-cloud1",
        job="SimonBarnett/bobiverse#10566",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat redqueen-cloud1 no_tokens_remaining"
    assert payload["title"] != "cloud seat redqueen-cloud1 redacted"
    assert "fix: the ear raises no_tokens_remaining with POST /bob/v1/intake" in payload["body"]