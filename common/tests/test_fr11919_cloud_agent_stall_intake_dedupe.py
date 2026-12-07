"""FR #11919: redqueen-cloud2 agent_stall intake; dedupe_key + stall GIVEUP (FR #11899)."""
from __future__ import annotations

import json
from pathlib import Path

import ear_cloud_workers as ecw


def test_report_agent_error_intake_key_pairs_dedupe(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ecw, "flush_queued_intake", lambda *_a, **_k: 0)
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

    ecw.report_agent_error(
        nick="redqueen-cloud2",
        job="FR SimonBarnett/bobiverse#11106",
        reason="agent_stall",
        detail="no DONE/NACK/GIVEUP after 1200s agent_log_bytes=149580",
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    doc = json.loads(sent["body"])
    idem = "cloud-agent:redqueen-cloud2:FR SimonBarnett/bobiverse#11106:agent_stall"
    assert doc["idempotency_key"] == idem
    assert doc["dedupe_key"] == "cloud-agent:redqueen:agent_stall"
    assert doc["title"] == "cloud seat redqueen-cloud2 agent_stall"


def test_fr11919_stall_wire_matches_redqueen_assign():
    line = ecw.agent_stall_giveup_line("FR", "SimonBarnett/bobiverse", "11919")
    assert line == "GIVEUP FR SimonBarnett/bobiverse#11919 reason=agent_stall"
    assert ecw.job_terminal(line, "FR", "SimonBarnett/bobiverse", "11919")