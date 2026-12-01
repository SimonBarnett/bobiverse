"""Offer pins must survive a gitjobs SQL round-trip."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gitjobs_store  # noqa: E402


def test_offered_to_is_in_payload_json():
    raw = gitjobs_store._payload_json(
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "11624",
            "offered_to": "redqueen-cloud2",
            "offered_ts": "2026-12-01T23:20:00Z",
        }
    )
    doc = json.loads(raw)
    assert doc["offered_to"] == "redqueen-cloud2"
    assert doc["offered_ts"] == "2026-12-01T23:20:00Z"
