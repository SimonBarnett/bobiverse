# -*- coding: utf-8 -*-
"""FR #14080: ircbob_ear must not EXIT 1 on stale install-root digest when live /report is fresh."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import _common as common  # noqa: E402


def _import_ircbob_ear():
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def _stale_digest(path: Path, *, mid: str = "flamingo") -> None:
    old = datetime(2026, 12, 5, 10, 47, tzinfo=timezone.utc)
    digest = {
        "ts": old.isoformat().replace("+00:00", "Z"),
        "machines": {
            mid: {
                "online": True,
                "status": "I am online",
                "lastSeen": old.isoformat().replace("+00:00", "Z"),
            },
            "marchhare": {
                "online": True,
                "status": "I am online",
                "lastSeen": old.isoformat().replace("+00:00", "Z"),
            },
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(digest), encoding="utf-8")


def _fresh_live_report(*, mids: list[str]) -> dict:
    now = datetime.now(timezone.utc)
    ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    machines = {}
    seen = (now - timedelta(seconds=30)).isoformat().replace("+00:00", "Z")
    for mid in mids:
        machines[mid] = {
            "online": True,
            "status": "I am online",
            "lastSeen": seen,
        }
    return {
        "ts": ts,
        "chairNick": "Jeeves",
        "queue": {"unaccepted": [], "accepted": []},
        "machines": machines,
    }


def _args(tmp_path: Path) -> SimpleNamespace:
    chair = tmp_path / "jeeves-home"
    chair.mkdir(parents=True, exist_ok=True)
    return SimpleNamespace(chair_home=str(chair), digest_home="")


@pytest.fixture(autouse=True)
def _ephemeral_guard(monkeypatch):
    monkeypatch.setattr(common, "_is_ephemeral_test_home", lambda _p: False)


def test_stale_install_root_digest_soft_ok_when_live_report_fresh(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / ".bobiverse").mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    _stale_digest(install / "home" / "digest.json", mid="flamingo")
    live = _fresh_live_report(mids=["flamingo", "marchhare"])

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setenv("COMPUTERNAME", "flamingo")
    monkeypatch.setattr(mod, "_local_machine_id", lambda: "flamingo")
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: live)

    payload, code = mod.check(_args(tmp_path))
    assert code == 0, payload
    assert payload["digest_source"] == "install_root_home"
    assert payload["findings"] == []
    assert payload.get("non_chair_overlay") is True
    assert any("FR #14080" in n or "live /report fresh lastSeen" in n for n in payload["notes"])


def test_stale_install_root_digest_still_fails_when_live_report_stale(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / ".bobiverse").mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    _stale_digest(install / "home" / "digest.json", mid="flamingo")
    live = {
        "ts": "2020-01-01T00:00:00Z",
        "chairNick": "Jeeves",
        "queue": {"unaccepted": [], "accepted": []},
        "machines": {
            "flamingo": {"online": True, "lastSeen": "2020-01-01T00:00:00Z"},
        },
    }

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setenv("COMPUTERNAME", "flamingo")
    monkeypatch.setattr(mod, "_local_machine_id", lambda: "flamingo")
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: live)

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert any("lastSeen stale" in f for f in payload["findings"])