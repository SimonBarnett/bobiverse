"""FR #14196: chair_progress must not exit 2 on ImportError for chair_log_freshness."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))


def _overlay_meta() -> dict:
    return {
        "non_chair_overlay": True,
        "live_report_url": "https://bob.ntsa.uk/bob/v1/report",
        "live_report_age_sec": 12,
        "live_chair_nick": "Jeeves",
        "local_queue_absent": True,
    }


def _load_module(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_fr14196", MON / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_try_load_chair_log_freshness_import_error_returns_none(
    monkeypatch: pytest.MonkeyPatch,
):
    import _common as common  # noqa: E402

    monkeypatch.setattr(
        common,
        "ensure_script_dir_on_path",
        lambda *a, **k: REPO / "common" / "scripts",
    )
    real_import = __import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "chair_log_freshness":
            raise ModuleNotFoundError("No module named 'chair_log_freshness'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr("builtins.__import__", fake_import)
    assert common.try_load_chair_log_freshness_module() is None


def test_fr14196_chair_progress_overlay_soft_ok_missing_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    m = _load_module("chair_progress")
    monkeypatch.setattr(m, "_try_load_chair_log_freshness", lambda: None)
    monkeypatch.setattr(m, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: True)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (False, {}))
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: _overlay_meta())
    payload, code = m.check(
        SimpleNamespace(chair_home=str(tmp_path / "c"), digest_home=str(tmp_path / "d"))
    )
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload.get("skipped") == "non_chair_overlay"
    notes = " ".join(str(n) for n in (payload.get("notes") or []))
    assert "14196" in notes or "chair_log_freshness_not_found" in notes


def test_fr14196_cmd_trace_stall_overlay_soft_ok_missing_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    m = _load_module("cmd_trace_stall")
    monkeypatch.setattr(m, "_try_load_clf", lambda: None)
    monkeypatch.setattr(m, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: True)
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: _overlay_meta())
    payload, code = m.check(
        SimpleNamespace(chair_home=str(tmp_path / "c"), digest_home=str(tmp_path / "d"))
    )
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload.get("skipped") == "non_chair_overlay"


def test_fr14196_sync_force_chair_log_freshness_script():
    text = (REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "sync-chair-log-freshness-force FR #14196" in text