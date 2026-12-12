"""FR #14495: chair_progress IndexError must return finding JSON (exit 1), not exit 2."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
CHAIR_PROGRESS_SRC = MON / "chair_progress.py"


def _load():
    spec = importlib.util.spec_from_file_location("chair_progress_fr14495", MON / "chair_progress.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.path.insert(0, str(MON))
    spec.loader.exec_module(mod)
    return mod


def _overlay() -> dict:
    return {
        "non_chair_overlay": True,
        "live_report_url": "https://bob.ntsa.uk/bob/v1/report",
        "live_report_age_sec": 8,
        "live_chair_nick": "Jeeves",
        "local_queue_absent": True,
    }


def test_fr14495_guard_returns_finding_not_error_on_chair_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    m = _load()
    home = tmp_path / "chair"
    digest = tmp_path / "digest"
    home.mkdir()
    digest.mkdir()

    def _boom(_args):
        raise IndexError(3)

    monkeypatch.setattr(m, "check", _boom)
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: None)
    monkeypatch.setattr(m, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: True)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (True, {"ok": True}))

    payload, code = m._check_guard_index_error(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_FINDING
    assert payload["ok"] is False
    assert payload.get("fingerprint") == m.CHAIR_PROGRESS_INDEX_FP
    assert "IndexError" in str(payload.get("error") or "")


def test_fr14495_main_wires_check_guard_index_error():
    """FR #14495: CLI must not call bare check() (IndexError would become exit 2)."""
    text = CHAIR_PROGRESS_SRC.read_text(encoding="utf-8")
    main_slice = text[text.index("def main(") : text.index("if __name__")]
    assert "_check_guard_index_error" in main_slice
    assert "run_check(" in main_slice


def test_fr14495_guard_soft_ok_with_overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    m = _load()
    home = tmp_path / "chair"
    digest = tmp_path / "digest"
    home.mkdir()
    digest.mkdir()

    def _boom(_args):
        raise IndexError(3)

    monkeypatch.setattr(m, "check", _boom)
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: _overlay())
    monkeypatch.setattr(m, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: False)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (False, {}))

    payload, code = m._check_guard_index_error(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload.get("skipped") == "non_chair_overlay"