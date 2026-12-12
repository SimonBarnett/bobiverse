"""FR #14495: chair_progress IndexError must emit chair_progress_index, not EXIT 2."""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"


def _load_monitor():
    spec = importlib.util.spec_from_file_location(
        "chair_progress_fr14495", MON / "chair_progress.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.path.insert(0, str(MON))
    spec.loader.exec_module(mod)
    return mod


def _overlay_meta() -> dict:
    return {
        "non_chair_overlay": True,
        "live_report_url": "https://bob.ntsa.uk/bob/v1/report",
        "live_report_age_sec": 8,
        "live_chair_nick": "Jeeves",
        "local_queue_absent": True,
    }


def test_fr14495_indexerror_soft_ok_when_live_report_fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Marchhare class: overlay missed first pass but public report was HTTP 200."""
    m = _load_monitor()
    home = tmp_path / "chair"
    digest = tmp_path / "digest"
    home.mkdir()
    digest.mkdir()
    live_doc = {"ts": time.time(), "chairNick": "Jeeves", "queue": {"unaccepted": []}}
    calls: list[dict] = []

    def fake_overlay(chair, digest, **kwargs):
        calls.append({"report": kwargs.get("report"), "fetch": kwargs.get("fetch", True)})
        if kwargs.get("report") is live_doc and kwargs.get("fetch") is False:
            return _overlay_meta()
        if kwargs.get("fetch", True) is False and kwargs.get("report") is live_doc:
            return _overlay_meta()
        return None

    class FakeClf:
        @staticmethod
        def progress_snapshot(_home):
            raise IndexError(3)

    monkeypatch.setattr(m, "_try_load_chair_log_freshness", lambda: FakeClf())
    monkeypatch.setattr(m, "non_chair_overlay", fake_overlay)
    monkeypatch.setattr(m, "fetch_live_report", lambda *a, **k: live_doc)
    monkeypatch.setattr(m, "live_report_is_fresh", lambda doc, **k: doc is live_doc)
    monkeypatch.setattr(m, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: False)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (True, {"ok": True}))

    payload, code = m.check(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload.get("fingerprint") == m.CHAIR_PROGRESS_INDEX_FP
    assert payload.get("skipped") == "non_chair_overlay"
    assert payload.get("findings") == []


def test_fr14495_indexerror_finding_not_error_on_local_chair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    m = _load_monitor()
    home = tmp_path / "chair"
    digest = tmp_path / "digest"
    home.mkdir()
    digest.mkdir()

    class FakeClf:
        @staticmethod
        def progress_snapshot(_home):
            raise IndexError(3)

    monkeypatch.setattr(m, "_try_load_chair_log_freshness", lambda: FakeClf())
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: None)
    monkeypatch.setattr(m, "fetch_live_report", lambda *a, **k: None)
    monkeypatch.setattr(m, "live_report_is_fresh", lambda *a, **k: False)
    monkeypatch.setattr(m, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: True)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (True, {"ok": True}))

    payload, code = m.check(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_FINDING
    assert payload["ok"] is False
    assert payload.get("fingerprint") == m.CHAIR_PROGRESS_INDEX_FP
    assert any(m.CHAIR_PROGRESS_INDEX_FP in str(f) for f in payload.get("findings") or [])