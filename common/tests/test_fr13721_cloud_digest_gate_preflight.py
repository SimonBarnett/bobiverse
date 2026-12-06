"""FR #13721: cloud seats refuse digest go-gate FRs before ACK/prompt."""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw
import gitclaim

DIGEST_ISSUE = {
    "title": "Digest: Grok Build fleet CLI",
    "body": "Kind: fr-digest\n\nThis digest is a go-gate, not an implementation ticket.\n",
    "state": "open",
    "labels": [
        {"name": "feature-request"},
        {"name": "fr-digest"},
        {"name": "digest"},
    ],
}


def test_fr_assign_digest_gate_reason_matches_chair_gate():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=DIGEST_ISSUE):
        why = ecw.fr_assign_digest_gate_reason(
            "SimonBarnett/bobiverse", "11390", token="t"
        )
    assert why and why.startswith("digest ")
    row = ecw.fr_assign_issue_to_gate_row(DIGEST_ISSUE)
    assert gitclaim.row_is_digest_gate(row)


def test_fr_assign_digest_gate_giveup_line():
    line = ecw.fr_assign_digest_gate_giveup_line(
        "FR", "SimonBarnett/bobiverse", "11390"
    )
    assert line == (
        "GIVEUP FR SimonBarnett/bobiverse#11390 reason=digest_go_gate_only"
    )
    assert ecw.cloud_intake_why("GIVEUP", line) == "digest_go_gate_only"


def test_fr_assign_digest_gate_reason_fail_open_without_issue():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=None):
        assert (
            ecw.fr_assign_digest_gate_reason("o/r", "1", token="t") is None
        )


def test_fr13721_run_one_seat_digest_gate_before_ack():
    text = inspect.getsource(ecw.run_one_seat)
    gate = text.index("fr_assign_digest_gate_reason(")
    ack = text.index("_receipt(ack_wire, ")
    assert gate < ack


def test_fr_assign_fetch_issue_parses_json():
    payload = json.dumps(DIGEST_ISSUE).encode("utf-8")

    class _Resp:
        status = 200

        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with mock.patch("urllib.request.urlopen", lambda *_a, **_k: _Resp()):
        got = ecw.fr_assign_fetch_issue("SimonBarnett/bobiverse", "11390", token="t")
    assert got is not None
    assert got["title"].startswith("Digest:")