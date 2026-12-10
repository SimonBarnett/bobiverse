# -*- coding: utf-8 -*-
"""FR #14264: ircbob_ear fingerprint ear:outbox_stuck_pos_eq_len + local heal."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "tools" / "monitor"


def _import_ircbob_ear():
    sys.path.insert(0, str(MONITOR))
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def _fresh_digest(path: Path, *, mid: str = "redqueen") -> None:
    now = datetime.now(timezone.utc)
    digest = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "machines": {
            mid: {
                "online": True,
                "status": "I am online",
                "lastSeen": (now - timedelta(seconds=20))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(digest), encoding="utf-8")


class _Args:
    def __init__(self, digest_home: Path):
        self.chair_home = str(digest_home / "jeeves-home")
        self.digest_home = str(digest_home)


def test_fr14264_finding_and_fingerprint_when_pos_eq_len(tmp_path: Path, monkeypatch):
    digest_home = tmp_path / "profile"
    digest_home.mkdir(parents=True)
    (digest_home / "jeeves-home").mkdir(parents=True)
    install = tmp_path / "bob"
    _fresh_digest(install / "home" / "digest.json", mid="redqueen")
    outbox = install / "home" / "outbox.txt"
    junk = ("PRIVMSG #redqueen :seat error x TypeError\n" * 200) + "z\n"
    outbox.write_text(junk, encoding="utf-8")

    import irc_agent

    irc_agent.save_outbox_pos(outbox, len(junk.encode("utf-8")))
    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_MIN_BYTES", "100")

    mod = _import_ircbob_ear()
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: True)
    monkeypatch.setattr(mod, "_install_root", lambda: install)
    monkeypatch.setattr(mod, "_local_machine_id", lambda: "redqueen")
    monkeypatch.setattr(mod, "_restart_service", lambda _n: (True, "Running"))
    monkeypatch.setenv("COMPUTERNAME", "redqueen")

    payload, code = mod.check(_Args(digest_home))
    assert code == 1, payload
    assert payload.get("fingerprint") == mod.OUTBOX_STUCK_POS_EQ_LEN_FP
    assert any("outbox-stuck-pos-eq-len" in f for f in payload["findings"])
    assert payload.get("outbox_stuck_heal", {}).get("healed") is True
    assert irc_agent.load_outbox_pos(outbox) == 0