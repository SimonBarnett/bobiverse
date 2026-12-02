"""FR #11922: bare shop GIVEUP without reason= files intake by class, not the verb."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_cloud_intake_why_bare_giveup_is_not_shop_verb():
    line = "GIVEUP FR SimonBarnett/zz-wh-probe#99999901"
    assert ecw.cloud_intake_why("GIVEUP", line) == "giveup_no_reason"


def test_bare_giveup_posts_intake_with_class_title(tmp_path):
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

    detail = "GIVEUP FR SimonBarnett/zz-wh-probe#99999901"
    ecw.report_agent_error(
        nick="redqueen-cloud2",
        job="SimonBarnett/zz-wh-probe#99999901",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat redqueen-cloud2 giveup_no_reason"
    assert payload["title"] != "cloud seat redqueen-cloud2 GIVEUP"
    assert payload["idempotency_key"].endswith(":giveup_no_reason")
    assert "fix: the ear raises giveup_no_reason with POST /bob/v1/intake" in payload["body"]