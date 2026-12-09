"""FR #14157: chair_progress must not exit 2 on non-chair overlay (IndexError / stale locals)."""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
SCRIPTS = REPO / "common" / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load_monitor():
    spec = importlib.util.spec_from_file_location(
        "chair_progress_fr14157", MON / "chair_progress.py"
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
        "live_report_age_sec": 12,
        "live_chair_nick": "Jeeves",
        "local_queue_absent": True,
    }


def test_fr14157_soft_ok_stale_local_logs_with_overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Non-chair host with stale local logs must not EXIT 1 when live report is fresh."""
    m = _load_monitor()
    home = tmp_path / "chair"
    digest = tmp_path / "digest"
    home.mkdir()
    digest.mkdir()
    install = tmp_path / "jeeves"
    (install / "logs").mkdir(parents=True)
    stdout = install / "logs" / "stdout.log"
    stdout.write_text("stale\n", encoding="utf-8")
    old = time.time() - 7200
    import os

    os.utime(stdout, (old, old))
    (home / "cmd-trace.log").write_text("stale\n", encoding="utf-8")
    os.utime(home / "cmd-trace.log", (old, old))
    monkeypatch.setenv("BOB_CHAIR_PROGRESS_MAX_AGE_S", "60")
    monkeypatch.setenv("BOB_JEEVES_INSTALL", str(install))
    monkeypatch.setattr(m, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: True)
    monkeypatch.setattr(
        m,
        "probe_local_health",
        lambda *a, **k: (
            True,
            {
                "ok": True,
                "progress_ok": False,
                "progress_reason": "stale_logs",
                "stdout_age_s": 7200,
                "cmd_trace_age_s": 7200,
                "progress_max_age_s": 60,
            },
        ),
    )
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: _overlay_meta())
    payload, code = m.check(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload["findings"] == []
    assert payload.get("skipped") == "non_chair_overlay"
    assert payload.get("non_chair_overlay") is True


def test_fr14157_indexerror_snapshot_soft_ok_with_overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    monkeypatch.setattr(m, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(m, "_port_listening", lambda *_a, **_k: False)
    monkeypatch.setattr(m, "probe_local_health", lambda *a, **k: (False, {}))
    monkeypatch.setattr(m, "non_chair_overlay", lambda *a, **k: _overlay_meta())
    payload, code = m.check(SimpleNamespace(chair_home=str(home), digest_home=str(digest)))
    assert code == m.EXIT_OK
    assert payload["ok"] is True
    assert payload["findings"] == []
    assert payload.get("skipped") == "non_chair_overlay"
    notes = " ".join(str(n) for n in (payload.get("notes") or []))
    assert "IndexError" in notes or "14157" in notes