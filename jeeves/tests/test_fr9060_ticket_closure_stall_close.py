"""FR #9060: ticket_closure auto-closes stall receipts when subject issue closes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

MONITOR = Path(__file__).resolve().parents[1] / "tools" / "monitor"
if str(MONITOR) not in sys.path:
    sys.path.insert(0, str(MONITOR))

import ticket_closure as tc  # noqa: E402


@pytest.fixture()
def homes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    (digest / "focus.json").write_text(
        json.dumps({"repos": ["SimonBarnett/skills-visionary", "SimonBarnett/bobiverse"]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    return chair, digest


def test_ingest_skills_visionary_close_triggers_stall_auto_close(homes, monkeypatch):
    chair, digest = homes
    calls: list[tuple[str, int]] = []

    def fake_on_closed(row):
        calls.append((str(row.get("repo")), int(row.get("number"))))
        return [{"action": "closed", "number": 9060}]

    monkeypatch.setattr(tc, "_maybe_close_stall_receipts", fake_on_closed)

    payload = {
        "action": "closed",
        "repository": {"full_name": "SimonBarnett/skills-visionary"},
        "issue": {
            "number": 176,
            "title": "lesson(...)",
            "body": "",
            "closed_at": "2026-11-22T18:00:00Z",
        },
    }
    out = tc.ingest_github_webhook(
        digest,
        "issues",
        payload,
        delivery_id="d9060",
        chair_home=chair,
        digest_home=digest,
    )
    assert out.get("accepted") is True
    assert calls == [("SimonBarnett/skills-visionary", 176)]
    assert out.get("stall_receipt_auto_close")