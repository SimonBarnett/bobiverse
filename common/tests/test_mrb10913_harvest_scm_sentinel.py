"""MRB #10913 hostile: ctypes SCM SERVICE_TABLE_ENTRY lesson stays contiguous in harvest book."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)
NEEDLE = (
    "SCM SERVICE_TABLE_ENTRY sentinel row: never assign None to WINFUNCTYPE fields"
)
ANCHOR = "<!-- harvest-tip:intake-in_3da791413a8f4ca7 -->"


def _utf8_no_bom(path: Path) -> str:
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), path
    text = raw.decode("utf-8")
    for ln in text.splitlines():
        assert not ln.startswith("<<<<<<< "), path
        assert not ln.startswith("======= "), path
        assert not ln.startswith(">>>>>>> "), path
    return text


def test_mrb10913_harvest_scm_sentinel_lesson_contiguous():
    text = _utf8_no_bom(HARVEST)
    assert ANCHOR in text
    idx = text.index(ANCHOR)
    window = text[idx : idx + 280]
    assert NEEDLE in window
    assert "calloc row 1 alone" in window


def test_mrb10913_harvest_airc_hide03_contiguous():
    text = _utf8_no_bom(HARVEST)
    anchor = "<!-- harvest-tip:intake-in_a6cd58328d3f4846 -->"
    assert anchor in text
    idx = text.index(anchor)
    window = text[idx : idx + 200]
    assert "AIRC-HIDE-03" in window
    assert "never sdset before Install-Airc Start-Service" in window