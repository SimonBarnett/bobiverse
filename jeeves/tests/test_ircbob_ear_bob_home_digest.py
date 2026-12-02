# -*- coding: utf-8 -*-
"""FR #10561: ircbob_ear bob-home digest resolution + non-chair overlay."""
from __future__ import annotations

import json
import os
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


def _fresh_report():
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "ts": ts,
        "chairNick": "Jeeves",
        "queue": {"unaccepted": [{"id": 1}], "accepted": []},
    }


def _fresh_digest(path: Path, *, mid: str = "flamingo", online: bool = True) -> None:
    now = datetime.now(timezone.utc)
    digest = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "machines": {
            mid: {
                "online": online,
                "status": "I am online" if online else "I am offline",
                "lastSeen": (now - timedelta(seconds=10))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(digest), encoding="utf-8")


def _args(tmp_path: Path, digest_home: str | None = None) -> SimpleNamespace:
    chair = tmp_path / "jeeves-home"
    chair.mkdir(parents=True, exist_ok=True)
    profile = tmp_path / "profile-bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    return SimpleNamespace(
        chair_home=str(chair),
        digest_home="" if digest_home is None else digest_home,
    )


@pytest.fixture(autouse=True)
def _ephemeral_guard(monkeypatch):
    monkeypatch.setattr(common, "_is_ephemeral_test_home", lambda _p: False)


def test_flamingo_install_root_digest_fallback(tmp_path: Path, monkeypatch):
    """Profile digest missing; install-root home/digest.json is fresh → exit 0."""
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    bob_home = install / "home"
    _fresh_digest(bob_home / "digest.json", mid="flamingo")

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setenv("COMPUTERNAME", "flamingo")

    payload, code = mod.check(_args(tmp_path))
    assert code == 0, payload
    assert payload["digest_source"] == "install_root_home"
    assert Path(payload["path"]) == bob_home / "digest.json"
    assert payload["heal"] is None


def test_explicit_digest_home_no_fallback(tmp_path: Path, monkeypatch):
    profile = tmp_path / "explicit-home"
    profile.mkdir()
    install = tmp_path / "bob-install"
    _fresh_digest(install / "home" / "digest.json")

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(
        common,
        "non_chair_overlay",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no overlay")),
    )

    payload, code = mod.check(
        SimpleNamespace(chair_home=str(tmp_path), digest_home=str(profile))
    )
    assert code == 1, payload
    assert any("digest.json missing" in f for f in payload["findings"])


def test_env_override_no_fallback(tmp_path: Path, monkeypatch):
    profile = tmp_path / "profile-bobiverse"
    profile.mkdir()
    env_home = tmp_path / "env-digest"
    env_home.mkdir()
    install = tmp_path / "bob-install"
    _fresh_digest(install / "home" / "digest.json")

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(env_home))
    monkeypatch.setattr(
        common,
        "non_chair_overlay",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no overlay")),
    )

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert payload["digest_source"] == "env"
    assert any("digest.json missing" in f for f in payload["findings"])


def test_profile_wins_when_both_exist(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    _fresh_digest(profile / "digest.json", mid="chair-only")
    install = tmp_path / "bob-install"
    _fresh_digest(install / "home" / "digest.json", mid="install-only")

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(mod, "_install_root", lambda: install)

    payload, code = mod.check(_args(tmp_path))
    assert code == 0, payload
    assert payload["digest_source"] == "profile"
    assert Path(payload["path"]) == profile / "digest.json"


def test_gate_reads_install_root_offline_local(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    _fresh_digest(install / "home" / "digest.json", mid="flamingo", online=False)

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 1)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setenv("COMPUTERNAME", "flamingo")
    monkeypatch.setattr(mod, "_local_machine_id", lambda: "flamingo")

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert any("ear-down gate" in f for f in payload["findings"])


def test_non_chair_overlay_missing_digest(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    (install / "home").mkdir(parents=True)

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 1)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: _fresh_report())

    payload, code = mod.check(_args(tmp_path))
    assert code == 0, payload
    assert payload.get("non_chair_overlay") is True
    assert payload["findings"] == []
    assert any("non-chair soft-ok" in n for n in payload["notes"])


def test_overlay_blocked_stale_report(tmp_path: Path, monkeypatch):
    profile = tmp_path / "profile-bobiverse"
    profile.mkdir()
    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: tmp_path / "bob-install")
    monkeypatch.setattr(
        common,
        "fetch_live_report",
        lambda **_k: {"ts": "2020-01-01T00:00:00Z", "queue": {}},
    )

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert "non_chair_overlay" not in payload


def test_fr10676_missing_digest_soft_ok_with_local_queue(tmp_path: Path, monkeypatch):
    """Walrus overlay may have queue.json without being chair (FR #10676)."""
    args = _args(tmp_path)
    (Path(args.chair_home) / "queue.json").write_text('{"unaccepted":[]}', encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    (install / "home").mkdir(parents=True)

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 1)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: _fresh_report())

    payload, code = mod.check(args)
    assert code == 0, payload
    assert payload.get("non_chair_overlay") is True
    assert payload["findings"] == []
    assert any("non-chair soft-ok" in n for n in payload["notes"])


def test_fr10676_missing_digest_unknown_child_probe(tmp_path: Path, monkeypatch):
    """Unknown child probe is not ear-down for missing digest overlay."""
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    profile = tmp_path / ".bobiverse"
    profile.mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    (install / "home").mkdir(parents=True)

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: None)
    monkeypatch.setattr(mod, "_ear_child_count", lambda: None)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: _fresh_report())

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert payload.get("non_chair_overlay") is True
    assert not any("digest.json missing" in f for f in payload["findings"])
    assert any("probe unknown" in f for f in payload["findings"])


def test_overlay_blocked_enospc(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / ".bobiverse").mkdir(parents=True, exist_ok=True)
    install = tmp_path / "bob-install"
    (install / "home").mkdir(parents=True, exist_ok=True)
    mod = _import_ircbob_ear()
    monkeypatch.setattr(
        mod.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=int(0.5 * 1024**3)),
    )
    monkeypatch.setattr(mod, "min_free_gb", lambda: 2.0)
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 1)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(mod, "_scan_enospc_logs", lambda: ["stderr.log: ENOSPC"])
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: _fresh_report())

    payload, code = mod.check(_args(tmp_path))
    assert code == 1, payload
    assert any("ENOSPC" in f for f in payload["findings"])
    assert any("digest.json missing" in f for f in payload["findings"])
    assert any("non-chair overlay blocked: enospc" in n for n in payload["notes"])