# -*- coding: utf-8 -*-
"""FR #12313: public report 200 XOR public digest hang => EXIT 1 (non-chair too)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
JEEVES = ROOT / "jeeves"
MON = JEEVES / "tools" / "monitor"
sys.path.insert(0, str(MON))

import _common as common  # noqa: E402
import health  # noqa: E402
import webhooks_up_with_chair as wuc  # noqa: E402

WEBHOOKS_DOC = JEEVES / "docs" / "webhooks.md"
AGENTS = JEEVES / "AGENTS.md"


def test_fr12313_docs_mention_report_ok_digest_hang():
    wh = WEBHOOKS_DOC.read_text(encoding="utf-8")
    assert "12313" in wh
    assert "webhook:report_ok_digest_hang" in wh
    agents = AGENTS.read_text(encoding="utf-8")
    assert "12313" in agents
    mon_src = (MON / "_common.py").read_text(encoding="utf-8")
    assert common.REPORT_OK_DIGEST_HANG_FP in mon_src


def test_fr12313_webhooks_non_chair_public_digest_timeout_is_finding(monkeypatch):
    """ircJeeves missing (REDQUEEN-class) still fails when public digest hangs."""
    monkeypatch.setenv("BOB_WEBHOOKS_UP_AUTO", "0")
    monkeypatch.setattr(wuc, "_service_state", lambda name: "missing")
    monkeypatch.setattr(wuc, "_service_start_type", lambda name: "missing")
    monkeypatch.setattr(wuc, "_port_listening", lambda *a, **k: False)
    monkeypatch.setattr(wuc, "probe_local_report", lambda *a, **k: (False, 0, "refused"))
    monkeypatch.setattr(wuc, "probe_public_report", lambda *a, **k: (True, 200, "status=200"))
    monkeypatch.setattr(
        wuc,
        "probe_public_digest",
        lambda *a, **k: (False, 0, "TimeoutError:The read operation timed out"),
    )
    monkeypatch.setattr(wuc, "probe_local_digest", lambda *a, **k: (True, 200, "status=200"))
    monkeypatch.setattr(
        wuc,
        "resolve_homes",
        lambda args: (Path("C:/tmp/chair"), Path("C:/tmp/digest")),
    )
    monkeypatch.setattr(
        wuc,
        "non_chair_overlay",
        lambda *a, **k: {"non_chair_overlay": True, "live_report_ts": "fresh"},
    )
    payload, code = wuc.check(SimpleNamespace(dry_run=False))
    assert code == wuc.EXIT_FINDING
    assert payload["ok"] is False
    assert payload.get("fingerprint") == common.REPORT_OK_DIGEST_HANG_FP
    assert any("12313" in f for f in payload["findings"])
    assert payload.get("non_chair_overlay") is not True


def test_fr12313_health_non_chair_overlay_does_not_soft_pass_digest_hang(
    tmp_path, monkeypatch
):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()

    monkeypatch.setenv("BOB_HEALTH_AUTO", "0")
    monkeypatch.setattr(health, "_service_state", lambda name: "missing")
    monkeypatch.setattr(health, "_service_start_type", lambda name: "Automatic")
    monkeypatch.setattr(health, "_bobcallback_ok", lambda: ("missing/task:missing", False))
    monkeypatch.setattr(health, "probe_local_report", lambda *a, **k: (False, 0, "refused"))
    monkeypatch.setattr(health, "probe_public_report", lambda *a, **k: (True, 200, "status=200"))
    monkeypatch.setattr(
        health,
        "probe_public_digest",
        lambda *a, **k: (False, 0, "TimeoutError:The read operation timed out"),
    )
    monkeypatch.setattr(health, "probe_local_digest", lambda *a, **k: (False, 0, "not_used"))

    def _overlay(*_a, **_k):
        return {"non_chair_overlay": True, "live_report_ts": "fresh"}

    monkeypatch.setattr(health, "non_chair_overlay", _overlay)
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: {"ts": "2026-01-01T00:00:00Z"})

    args = SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)
    payload, code = health.check(args)
    assert code == health.EXIT_FINDING
    assert payload.get("fingerprint") == common.REPORT_OK_DIGEST_HANG_FP
    assert any("12313" in f for f in payload["findings"])
    assert payload.get("non_chair_overlay") is not True