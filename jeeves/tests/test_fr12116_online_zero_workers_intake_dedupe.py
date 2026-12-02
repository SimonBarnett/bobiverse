"""FR #12116: online_zero_workers monitor rows carry per-machine intake dedupe_key."""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import online_zero_workers as oz  # noqa: E402


def _stall_dedupe(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def test_machine_row_includes_dedupe_key_matching_stall_filer():
    fp = "stall:online-zero-workers:redqueen"
    rows = oz.collect_online_zero_machines(
        {"redqueen": {"online": True, "workers": []}},
        offerable_count=3,
    )
    assert len(rows) == 1
    assert rows[0]["fingerprint"] == fp
    assert rows[0]["dedupe_key"] == _stall_dedupe(fp)


def test_duplicate_machine_casing_collapses_to_one_row():
    machines = {
        "Redqueen": {"online": True, "workers": []},
        "redqueen": {"online": True, "worker_list": []},
        "flamingo": {"online": True, "workers": [{"nick": "a"}]},
    }
    rows = oz.collect_online_zero_machines(machines, offerable_count=2)
    assert [r["machine"] for r in rows] == ["Redqueen"]
    assert len(rows) == 1


def test_payload_fingerprints_and_dedupe_keys_unique(tmp_path, monkeypatch):
    import _common as common  # noqa: E402

    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    # No queue.json: exercise live_report path (same as test_fr9462_online_zero_workers_monitor).

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {
        "ts": ts,
        "queue": {"offerable_count": 5},
        "machines": {
            "Redqueen": {"online": True, "workers": []},
            "REDQUEEN": {"online": True, "workers": []},
        },
    }
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: doc)
    from types import SimpleNamespace

    payload, code = oz.check(
        SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)
    )
    assert code == common.EXIT_FINDING
    assert payload["fingerprints"] == ["stall:online-zero-workers:redqueen"]
    assert len(payload["dedupe_keys"]) == 1
    assert payload["dedupe_keys"][0] == _stall_dedupe("stall:online-zero-workers:redqueen")