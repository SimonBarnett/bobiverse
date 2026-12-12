"""FR #14438: cloud MEF outbox monitoring and DONE/NACK terminal wire."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import cloud_seat_shop_wire as csw

REPO = "SimonBarnett/bobiverse"
PR = "https://github.com/SimonBarnett/bobiverse/pull/99"


def _lines(box: Path) -> list[str]:
    return [ln for ln in box.read_text(encoding="utf-8").splitlines() if ln.strip()]


def test_monitoring_order_and_redaction(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    w = csw.CloudSeatOutboxWriter(box, "#flamingo", "FR", REPO, "14438")
    w.append_monitoring("status", '{"status":"RUNNING"}')
    w.append_monitoring("assistant", '{"text":"hello shop"}')
    w.append_monitoring("tool_call", '{"name":"shell","status":"started","args":{"token":"sekret"}}')
    w.append_monitoring("heartbeat", "{}")
    lines = _lines(box)
    assert lines == [
        "PRIVMSG #flamingo :cloud: status RUNNING",
        "PRIVMSG #flamingo :cloud: hello shop",
        "PRIVMSG #flamingo :cloud: tool shell started",
    ]
    assert "sekret" not in "\n".join(lines)


def test_terminal_done_then_suppress_duplicate(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    w = csw.CloudSeatOutboxWriter(box, "#flamingo", "FR", REPO, "14438")
    w.append_monitoring("status", '{"status":"FINISHED"}')
    first = w.append_terminal("FINISHED", PR)
    second = w.append_terminal("FINISHED", PR)
    assert first == f"DONE FR {REPO}#14438 {PR}"
    assert second is None
    assert _lines(box)[-1] == f"PRIVMSG #flamingo :DONE FR {REPO}#14438 {PR}"


def test_terminal_nack_reasons(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    w = csw.CloudSeatOutboxWriter(box, "#flamingo", "MRB", REPO, "12")
    assert w.append_terminal("FAILED", "") == f"NACK MRB {REPO}#12 reason=cloud_failed"
    w2 = csw.CloudSeatOutboxWriter(box, "#flamingo", "FR", REPO, "123")
    assert (
        w2.append_terminal("FINISHED", "")
        == f"NACK FR {REPO}#123 reason=cloud_finished_without_pull_url"
    )
    lines = _lines(box)
    assert any("reason=cloud_failed" in ln for ln in lines)
    assert any("reason=cloud_finished_without_pull_url" in ln for ln in lines)


def test_nack_reason_mapping():
    assert csw.nack_reason("CANCELLED", "") == "cloud_cancelled"
    assert csw.nack_reason("ERROR", "") == "cloud_error"


def test_valid_pull_url():
    assert csw.valid_pull_url(PR)
    assert not csw.valid_pull_url("http://example.com/pull/1")