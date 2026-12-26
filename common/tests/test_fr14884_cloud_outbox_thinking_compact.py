"""FR #14884: cloud seat outbox drops thinking monitoring and compacts after each job."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import ear_cloud_workers as ecw  # noqa: E402
from cloud_seat_shop_wire import CloudSeatOutboxWriter  # noqa: E402
from outbox_io import compact_outbox_wire_lines  # noqa: E402

REPO = "SimonBarnett/bobiverse"
DONE = (
    "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14884 "
    "https://github.com/SimonBarnett/bobiverse/pull/1"
)


def test_feedback_texts_skips_thinking():
    lines = ecw.feedback_texts("thinking", '{"text":"The user wants me to read the prompt."}')
    assert lines == []


def test_cloud_writer_skips_thinking_monitoring(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    w = CloudSeatOutboxWriter(box, "#redqueen", "FR", REPO, "14884")
    w.append_monitoring("thinking", '{"text":"Still planning the fix."}')
    w.append_monitoring("status", '{"status":"RUNNING"}')
    text = box.read_text(encoding="utf-8")
    assert "thinking" not in text.lower()
    assert "status RUNNING" in text


def test_compact_after_job_drops_agent_thinking_lines(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    think = "thinking The user wants me to append DONE next."
    box.write_text("\n".join([DONE, think, "PRIVMSG #redqueen :cloud: editing ear_cloud_workers.py"]) + "\n", encoding="utf-8")
    stats = compact_outbox_wire_lines(box)
    assert stats["rotated"] is True
    assert stats["dropped"] >= 2
    kept = box.read_text(encoding="utf-8")
    assert "thinking" not in kept.lower()
    assert "DONE FR" in kept


def test_ear_cloud_workers_compacts_when_cloud_job_ends():
    src = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
    assert src.count("maybe_compact_seat_outbox(outbox, log, nick)") >= 2


def test_cloud_seat_shop_wire_cs_skips_thinking():
    src = (ROOT / "bob" / "dotnet" / "seats" / "cloud" / "CloudSeatShopWire.cs").read_text(encoding="utf-8")
    assert "FR #14884" in src
    assert 'if (kind == "thinking")' in src