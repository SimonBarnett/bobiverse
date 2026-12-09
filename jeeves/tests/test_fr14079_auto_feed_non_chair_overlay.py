"""FR #14079: auto_feed must not EXIT 1 on non-chair when local auto-feed config is absent."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import _common as common  # noqa: E402
import auto_feed  # noqa: E402
import idle_seats  # noqa: E402


def _fresh_report(**extra):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {
        "ts": ts,
        "chairNick": "Jeeves",
        "queue": {
            "unaccepted": [{"id": 1, "task": "FR", "repo": "SimonBarnett/bobiverse"}],
            "accepted": [],
            "offerable_count": 2,
        },
        "machines": {
            "redqueen": {
                "workers": {
                    "1": {"state": "idle", "nick": "redqueen-1", "pid": "1"},
                }
            }
        },
    }
    doc.update(extra)
    return doc


def _args(chair: Path, digest: Path):
    return SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)


def _homes(tmp_path: Path):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    return chair, digest


def test_non_chair_missing_config_soft_ok_even_with_idle_offerable(tmp_path, monkeypatch):
    """Digest #14074 child: redqueen monitor must not fault on absent local auto-feed.json."""
    chair, digest = _homes(tmp_path)
    rep = _fresh_report()
    monkeypatch.setenv("JEEVES_MONITOR_LIVE_REPORT_FIXTURE", json.dumps(rep))
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: rep)
    doc, code = auto_feed.check(_args(chair, digest))
    assert code == common.EXIT_OK
    assert doc["ok"] is True
    assert doc["configured"] is False
    assert doc["findings"] == []
    assert doc.get("non_chair_overlay") is True
    assert any("14079" in n or "non-chair" in n.lower() for n in (doc.get("notes") or []))


def test_chair_missing_config_still_alerts_when_idle_offerable(tmp_path, monkeypatch):
    chair, digest = _homes(tmp_path)
    (chair / "queue.json").write_text('{"unaccepted":[]}\n', encoding="utf-8")
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda args: (
            {
                "idle_seats": [{"nick": "flamingo-1"}],
                "offerable_for_live_seats": 2,
                "findings": ["idle"],
            },
            common.EXIT_FINDING,
        ),
    )
    doc, code = auto_feed.check(_args(chair, digest))
    assert code == common.EXIT_FINDING
    assert doc["ok"] is False
    assert "auto-feed off" in " ".join(doc["findings"])