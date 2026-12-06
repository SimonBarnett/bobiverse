"""FR #13547: cloud seat GIVEUP intake titles; grok agent.exe profile scan."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_cloud_intake_why_agent_exe_sentence_not_truncated_to_the():
    line = (
        "GIVEUP FR SimonBarnett/jeeves-mcp#121 "
        "reason=The term 'agent.exe' is not recognized as a command"
    )
    assert ecw.cloud_intake_why("GIVEUP", line) == "agent_missing"


def test_giveup_agent_missing_intake_title(tmp_path):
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

    detail = (
        "GIVEUP FR SimonBarnett/jeeves-mcp#121 "
        "reason=The term 'agent.exe' is not recognized as a command"
    )
    ecw.report_agent_error(
        nick="marchhare-cursor1",
        job="SimonBarnett/jeeves-mcp#121",
        reason="GIVEUP",
        detail=detail,
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    payload = sent["body"]
    assert isinstance(payload, dict)
    assert payload["title"] == "cloud seat marchhare-cursor1 agent_missing"
