"""MRB #10828 hostile: bob-worker lesson pins grok-context ops intake as skip_fr receipt."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

LESSONS = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"
NEEDLE = (
    "ops: bob-worker grok-context-unsupported-by-cli is a healthy-seat receipt"
    " --- title must match worker_start_model intake byte-for-byte; chair enqueues as shop FR"
    " (issue_skip_fr_reason None; not grok_context_ops_receipt skip; FR #10830 / PR #10972)"
)


def test_mrb10828_hostile_grok_context_ops_receipt_lesson_contiguous():
    text = LESSONS.read_text(encoding="utf-8")
    assert NEEDLE in text, "lesson must state skip_fr receipt playbook contiguously"
    assert "harvest-tip:intake-in_4b0f3a9e52de4af4" in text
    raw = LESSONS.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    idx = text.index(NEEDLE)
    assert idx < text.index("<!-- harvest-lessons-eof -->")