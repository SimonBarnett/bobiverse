# -*- coding: utf-8 -*-
"""FR #11707: ircbob_ear remediates disk before heal when ENOSPC in ear logs.

When stderr shows ENOSPC / errno 28 and Restart-Service heal would fail on a
full volume, run Invoke-BobiverseDiskStarvationRemediate locally first (class
marchhare #11707 / #9496 recurrence).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "tools" / "monitor" / "ircbob_ear.py"


def _import_ircbob_ear():
    sys.path.insert(0, str(MONITOR.parent))
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def _patch_enospc_disk_low(monkeypatch, mod) -> None:
    """FR #12247: remediate path needs active ENOSPC (free_gb < min)."""
    monkeypatch.setattr(
        mod.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=int(0.5 * 1024**3)),
    )
    monkeypatch.setattr(mod, "min_free_gb", lambda: 2.0)


def _fresh_digest(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    digest = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "machines": {
            "redqueen": {
                "online": True,
                "status": "I am online",
                "lastSeen": (now - timedelta(seconds=10))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        },
    }
    (tmp_path / "digest.json").write_text(json.dumps(digest), encoding="utf-8")
    (tmp_path / "jeeves-home").mkdir(parents=True, exist_ok=True)


class _Args:
    def __init__(self, tmp_path: Path, *, dry_run: bool = False):
        self.chair_home = str(tmp_path / "jeeves-home")
        self.digest_home = str(tmp_path)
        self.dry_run = dry_run


def test_fr11707_enospc_triggers_remediate_before_heal(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    _patch_enospc_disk_low(monkeypatch, mod)
    remediate_calls: list[str] = []
    heal_order: list[str] = []

    def remediate(machine: str, **_kw):
        remediate_calls.append(machine)
        heal_order.append("remediate")
        return {"ok": True, "machine": machine, "dry_run": _kw.get("dry_run", False)}

    def restart(_n):
        heal_order.append("restart")
        return False, "still-no-child"

    monkeypatch.setattr(mod, "_local_machine_id", lambda: "redqueen")
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 0)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: False)
    monkeypatch.setattr(mod, "_restart_service", restart)
    monkeypatch.setattr(
        mod, "_scan_enospc_logs", lambda: ["stderr.log: ENOSPC errno 28"]
    )
    monkeypatch.setattr(mod, "_maybe_remediate_enospc", remediate)

    payload, code = mod.check(_Args(tmp_path))
    assert remediate_calls == ["redqueen"]
    assert heal_order[0] == "remediate"
    assert "restart" in heal_order
    assert payload.get("enospc_remediate") is not None
    assert code == 1


def test_fr11707_enospc_remediate_disabled_skips(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    _patch_enospc_disk_low(monkeypatch, mod)
    monkeypatch.setenv("BOB_IRCBOB_EAR_ENOSPC_REMEDIATE", "0")
    monkeypatch.setattr(mod, "_local_machine_id", lambda: "redqueen")
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 0)
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: False)
    monkeypatch.setattr(mod, "_restart_service", lambda _n: (False, "dry"))
    monkeypatch.setattr(
        mod, "_scan_enospc_logs", lambda: ["stderr.log: ENOSPC errno 28"]
    )

    payload, code = mod.check(_Args(tmp_path))
    assert payload.get("enospc_remediate") is None
    assert not any("enospc disk remediate" in n for n in payload.get("notes", []))
    assert code == 1


def test_fr11707_module_exports_remediate_helper():
    mod = _import_ircbob_ear()
    assert callable(mod._enospc_remediate_enabled)
    assert callable(mod._maybe_remediate_enospc)