"""Product pins for the still-open Jeeves set that this diff implements."""
from __future__ import annotations

import inspect
import threading

import bobreport
import chan_workers
import ear_cloud_workers as ecw
import gitclaim
import irc_agent
import registered_machines as rm


def test_fr13144_shop_irc_nicks_beat_stale_worker_list(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"marchhare"})
    doc = bobreport.empty_digest()
    doc["machines"]["marchhare"] = {
        "id": "marchhare",
        "online": True,
        "workers": {},
        "worker_list": [
            {"nick": "marchhare-copilot1", "state": "idle", "updated": "2026-12-04T00:00:00Z"},
            {"nick": "marchhare-2", "state": "idle", "updated": "2026-12-04T00:00:00Z"},
        ],
    }
    bobreport.save_digest(tmp_path, doc)
    wk = chan_workers.WorkerTracker(tmp_path, post_fn=lambda _p: 204, log=lambda _m: None)
    wk.reconcile("#marchhare", {"marchhare-2", "Jeeves"})
    saved = bobreport.load_digest(tmp_path)
    assert "marchhare-copilot1" not in saved["machines"]["marchhare"]["shop_irc_nicks"]
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "marchhare-copilot1") is False
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "marchhare-2") is True


def test_fr13144_names_memory_beats_digest_when_chair_cannot_save(tmp_path, monkeypatch):
    """jeeves.exe save_digest is a no-op, so NAMES must still block ghost offers."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    chan_workers.clear_remembered_shop_irc_nicks()
    rm.save_registered(tmp_path, {"redqueen"})
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "workers": {},
        "worker_list": [
            {"nick": "redqueen-cloud1", "state": "idle", "updated": "2026-12-01T00:00:00Z"},
            {"nick": "redqueen-cursor1", "state": "idle", "updated": "2026-12-04T23:00:00Z"},
        ],
    }
    bobreport.save_digest(tmp_path, doc)
    monkeypatch.setattr(bobreport, "save_digest", lambda *_a, **_k: None)
    wk = chan_workers.WorkerTracker(tmp_path, post_fn=lambda _p: 204, log=lambda _m: None)
    wk.reconcile("#redqueen", {"redqueen-cursor1", "Jeeves"})
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "redqueen-cloud1") is False
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "redqueen-cursor1") is True
    fresh = "2026-12-04T23:19:00Z"
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "task": "FR",
                    "repo": "SimonBarnett/priority-mcp",
                    "id": "#992",
                    "title": "issued to an offline cloud seat",
                    "state": "open",
                    "offered_to": "redqueen-cloud1",
                    "offered_ts": fresh,
                    "offered_channel": "#redqueen",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    assert gitclaim.purge_offered_to_shop_absent(tmp_path) == 1
    left = gitclaim.load_unaccepted(tmp_path)
    assert not str(left[0].get("offered_to") or "").strip()
    chan_workers.clear_remembered_shop_irc_nicks()


def test_fr13144_empty_irc_list_is_known_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"marchhare"})
    doc = bobreport.empty_digest()
    doc["machines"]["marchhare"] = {
        "id": "marchhare",
        "worker_list": [{"nick": "marchhare-2", "state": "idle"}],
        "shop_irc_nicks": [],
    }
    bobreport.save_digest(tmp_path, doc)
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "marchhare-2") is False


def test_fr13114_cursor_launch_approves_skill_dag(tmp_path):
    argv = ecw.cursor_worker_argv(
        r"C:\Users\Administrator\AppData\Local\cursor-agent\agent.cmd",
        str(tmp_path),
        "marchhare-cloud1: FR SimonBarnett/bobiverse#13114",
        tmp_path / "run",
    )
    assert argv[0] == "powershell.exe"
    script = (tmp_path / "run" / "launch-cursor.ps1").read_text(encoding="utf-8")
    assert "--approve-mcps" in script
    mcp = (tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8")
    assert "skill-dag" in mcp
    assert "https://bob-mcp.ntsa.uk/mcp" in mcp


def test_fr12464_bored_waits_for_join_ack():
    assert ecw.cloud_join_ack(
        ":marchhare-cloud1!u@h JOIN :#marchhare",
        nick="marchhare-cloud1",
        shop="#marchhare",
    )
    assert not ecw.cloud_join_ack(
        ":irc.example 001 marchhare-cloud1 :Welcome",
        nick="marchhare-cloud1",
        shop="#marchhare",
    )
    src = inspect.getsource(ecw.run_one_seat)
    welcome = src.split('if " 001 "', 1)[1].split("if helo_sent and not joined", 1)[0]
    assert "_say_bored()" not in welcome
    assert "cloud_join_ack" in src


def test_fr13147_handler_crash_files_one_intake(monkeypatch):
    sites: list[str] = []

    def _report(component, exc, *, site="", **_k):
        sites.append(site)
        return {"ok": True, "component": component, "exc": type(exc).__name__}

    monkeypatch.setattr(irc_agent, "file_reader_drop", lambda exc, *, site: _report("jeeves", exc, site=site))
    client = irc_agent.Client.__new__(irc_agent.Client)

    def boom():
        raise AssertionError("reader assert")

    irc_agent.Client._call_handler(client, "handle_privmsg", boom)
    assert sites == ["irc-handler:handle_privmsg"]

    def quiet():
        raise ValueError("ordinary")

    irc_agent.Client._call_handler(client, "handle_privmsg", quiet)
    assert sites == ["irc-handler:handle_privmsg", "irc-handler:handle_privmsg"]

    class _Sock:
        def sendall(self, _b):
            raise OSError("socket closed")

    client.sock = _Sock()
    client.ready = threading.Event()
    client.ready.set()
    client.lock = threading.Lock()
    reconnected: list[bool] = []

    def _reconnect():
        reconnected.append(True)

    client.recv_idle_reconnect = _reconnect
    try:
        irc_agent.Client.send(client, "PING hi")
    except OSError:
        pass
    else:
        raise AssertionError("send should raise")
    # FR #13208: transient socket closed on send reconnects, no intake (same as #11855 outbox).
    assert len(sites) == 2
    assert reconnected == [True]
