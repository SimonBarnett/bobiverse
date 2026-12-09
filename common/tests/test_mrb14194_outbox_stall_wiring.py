"""MRB #14194: FR #14187 session idle + monitor outbox-stall wiring."""
from __future__ import annotations

import inspect
from pathlib import Path

import irc_agent

ROOT = Path(__file__).resolve().parents[2]


def test_session_idle_calls_watch_outbox_stall_after_publish_watch() -> None:
    src = inspect.getsource(irc_agent.Client.session)
    idle = src.split("while not self.stop.is_set() and not self.dead.wait", 1)
    assert len(idle) == 2
    body = idle[1]
    assert "watch_publish_loop()" in body
    assert "watch_outbox_stall()" in body
    assert body.index("watch_publish_loop()") < body.index("watch_outbox_stall()")


def test_drain_outbox_path_reloads_pos_from_disk() -> None:
    src = inspect.getsource(irc_agent.Client._drain_outbox_path)
    assert "load_outbox_pos(path)" in src
    assert "FR #14187" in src


def test_monitor_ircbob_ear_outbox_stall_finding_wired() -> None:
    text = (ROOT / "jeeves/tools/monitor/ircbob_ear.py").read_text(encoding="utf-8")
    assert "_outbox_stall_finding" in text
    assert "outbox-stall" in text
    assert "FR #14187" in text
    check = text.split("def _check_impl", 1)[1].split("def ", 1)[0]
    assert "_outbox_stall_finding" in check
    assert "findings.append(stall)" in check


def test_bob_ear_doc_mentions_outbox_stall_fr14187() -> None:
    text = (ROOT / "bob/docs/bob-ear.md").read_text(encoding="utf-8")
    assert "FR #14187" in text
    assert "watch_outbox_stall" in text
    assert "outbox-stall" in text
