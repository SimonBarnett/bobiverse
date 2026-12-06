# -*- coding: utf-8 -*-
"""FR #13744: !resync must surface BobWebhooks github-resync result on IRC."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobcallback  # noqa: E402
import chair_health  # noqa: E402


def test_bobcallback_resync_wait_runs_sync_and_returns_body(tmp_path, monkeypatch):
    seen: list[dict] = []

    def _once(home, *, force=False, log=None):
        seen.append({"force": force})
        return {"ok": True, "added": 26, "repos": ["SimonBarnett/bobiverse"], "note": ""}

    import webhook_resync

    monkeypatch.setattr(webhook_resync, "run_once", _once)
    code, body = bobcallback.handle_request(
        "POST",
        "/bob/v1/resync",
        {},
        b'{"wait":true}',
        "127.0.0.1",
        tmp_path,
    )
    assert code == 200
    out = json.loads(body.decode("utf-8"))
    assert out["added"] == 26
    assert seen and seen[0]["force"] is True


def test_bobcallback_resync_default_still_async_202(tmp_path, monkeypatch):
    import threading

    import webhook_resync

    monkeypatch.setattr(webhook_resync, "run_once", lambda *a, **k: {"ok": True, "added": 1})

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


def test_chair_request_resync_wait_parses_webhook_result(tmp_path, monkeypatch):
    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"ok": True, "added": 5, "repos": ["o/r"]}).encode()

    posts: list[bytes] = []

    def _urlopen(req, timeout=0):
        posts.append(req.data)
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
    assert posts == [b'{"wait":true}']
    assert out["post_ok"] is True
    assert out["webhook"]["added"] == 5
    line = chair_health.format_github_resync_irc_line(out)
    assert "github_resync: ok added=5" in line


def test_format_github_resync_irc_line_post_failed():
    line = chair_health.format_github_resync_irc_line(
        {"post_ok": False, "error": "URLError: refused"}
    )
    assert line.startswith("github_resync: failed")
    assert "refused" in line


def test_format_github_resync_irc_line_no_token():
    line = chair_health.format_github_resync_irc_line(
        {
            "post_ok": True,
            "webhook": {"ok": False, "error": "no token", "added": 0},
        }
    )
    assert "failed" in line
    assert "no token" in line


def test_irc_agent_resync_reply_includes_github_resync_line():
    text = (ROOT / "common" / "scripts" / "irc_agent.py").read_text(encoding="utf-8")
    chunk = text[text.find("if chair_commands.is_resync") : text.find("ch = chair_commands.parse_sweep")]
    assert "format_github_resync_irc_line" in chunk
    assert "request_resync()" in chunk


def test_net8_resync_posts_wait_true():
    body = (
        ROOT / "jeeves" / "service" / "commands" / "resync" / "ResyncWebhook.cs"
    ).read_text(encoding="utf-8")
    assert "wait" in body
    cmd = (
        ROOT / "jeeves" / "service" / "commands" / "resync" / "Command.cs"
    ).read_text(encoding="utf-8")
    assert "FormatIrcLine" in cmd