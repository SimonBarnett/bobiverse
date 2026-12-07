"""MRB #13890 hostile pins for FR #13888 Grok prefix skip parity with SeatWire."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_mrb13890_only_grok_line_yields_empty_sentence():
    assert ecw.agent_failure_sentence("0;grok") == ""


def test_mrb13890_agent_failure_sentence_source_skips_seatwire_prefixes():
    src = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
    start = src.index("def agent_failure_sentence")
    end = src.index("\ndef ", start + 1)
    chunk = src[start:end]
    assert '"0;grok"' in chunk and '"agent-exit"' in chunk
    assert 'line.startswith(("0;grok", "agent-exit"))' in chunk