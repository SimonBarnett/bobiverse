# -*- coding: utf-8 -*-
"""Webhooks owns the hourly GitHub resync. The chair only asks on !sync."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobcallback  # noqa: E402
import chair_commands  # noqa: E402
import chair_health  # noqa: E402


def test_sync_and_resync_are_the_same_command():
    assert chair_commands.is_resync("!sync")
    assert chair_commands.is_resync("!resync")
    assert not chair_commands.is_resync("!status")


def test_post_resync_queues_on_loopback(tmp_path, monkeypatch):
    seen: list[dict] = []

    def _once(home, *, force=False, log=None):
        seen.append({"home": Path(home), "force": force})
        return {"ok": True}

    import webhook_resync

    monkeypatch.setattr(webhook_resync, "run_once", _once)

    class _Now(threading.Thread):
        def start(self):
            self.run()

    monkeypatch.setattr(threading, "Thread", _Now)
    code, body = bobcallback.handle_request(
        "POST",
        "/bob/v1/resync",
        {},
        b"{}",
        "127.0.0.1",
        tmp_path,
    )
    assert code == 202
    assert b"queued" in body
    assert seen and seen[0]["force"] is True


def test_chair_request_resync_posts_and_does_not_call_github(tmp_path, monkeypatch):
    posts: list[tuple[str, bytes]] = []

    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok":true,"added":0,"repos":[]}'

    def _urlopen(req, timeout=0):
        posts.append((req.full_url, req.data))
        return _Resp()

    monkeypatch.setattr(chair_health.urllib.request, "urlopen", _urlopen)
    j = chair_health.ChairJobs(
        tmp_path,
        tmp_path,
        log=lambda _s: None,
        announce=lambda _s: None,
        token_loader=lambda: ("tok", "env"),
        spawn=False,
    )
    out = j.request_resync()
    assert posts == [("http://127.0.0.1:7700/bob/v1/resync", b'{"wait":true}')]
    assert out["post_ok"] is True
    assert chair_health.RESYNC_S >= 3600
