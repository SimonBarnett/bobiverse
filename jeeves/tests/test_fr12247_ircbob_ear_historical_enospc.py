# -*- coding: utf-8 -*-
"""FR #12247: historical ENOSPC in stderr must not EXIT 1 when volume is healthy."""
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


def _fresh_digest(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    digest = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "machines": {
            "flamingo": {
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
    def __init__(self, tmp_path: Path):
        self.chair_home = str(tmp_path / "jeeves-home")
        self.digest_home = str(tmp_path)
        self.dry_run = False


def test_fr12247_historical_enospc_ok_when_free_gb_healthy(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_ear_child_count", lambda: 1)
    monkeypatch.setattr(
        mod, "_scan_enospc_logs", lambda: ["stderr.log: not enough space on the disk"]
    )
    monkeypatch.setattr(mod, "_install_root", lambda: tmp_path)
    monkeypatch.setattr(
        mod.shutil,
        "disk_usage",
        lambda _p: SimpleNamespace(free=int(50 * 1024**3)),
    )
    monkeypatch.setattr(mod, "min_free_gb", lambda: 2.0)

    payload, code = mod.check(_Args(tmp_path))
    assert code == 0, payload
    assert not any("ENOSPC in ear log" in f for f in payload.get("findings") or [])
    assert any("historical stderr" in n for n in payload.get("notes") or [])