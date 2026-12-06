"""FR #12209: monitor EXIT 1 fingerprint for grok-pager agent-host h2 churn."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import grok_pager_h2_churn as gp  # noqa: E402


def _line(ts: str, msg: str) -> str:
    return json.dumps({"ts": ts, "msg": msg})


def test_monitor_exit_1_on_fixture_churn(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    base = now.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
    log = tmp_path / "unified.jsonl"
    lines = [
        _line(base, "agent-host shell output stream failed"),
        _line(base, "h2 protocol reset"),
        _line(base, "agent-host daemon started"),
        _line(base, "agent-host daemon started"),
        _line(base, "agent-host daemon started"),
    ]
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setenv("JEEVES_GROK_PAGER_H2_CHURN_FIXTURE", str(log))
    monkeypatch.setenv("BOB_MACHINE_ID", "redqueen")
    monkeypatch.setenv("BOB_GROK_PAGER_H2_WINDOW_S", "900")

    args = SimpleNamespace(dry_run=False, chair_home="", digest_home="")
    payload, code = gp.check(args)
    assert code == 1
    assert payload["fingerprint"] == "grok-pager:agent-host-h2-churn:redqueen"
    assert any("daemon_starts=" in f for f in payload["findings"])


def test_monitor_ok_when_fixture_calm(tmp_path, monkeypatch):
    log = tmp_path / "unified.jsonl"
    log.write_text(
        _line("2026-12-02T17:10:00Z", "prompt.enqueue grok-pager") + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_GROK_PAGER_H2_CHURN_FIXTURE", str(log))
    args = SimpleNamespace(dry_run=False, chair_home="", digest_home="")
    payload, code = gp.check(args)
    assert code == 0
    assert payload["ok"] is True