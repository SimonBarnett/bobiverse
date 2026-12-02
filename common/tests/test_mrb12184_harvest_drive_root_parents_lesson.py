"""MRB #12184: drive-root parents[3] lesson stays in harvest; bored mute stays in jeeves-troubleshooting."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TROUBLESHOOTING = (
    ROOT
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-troubleshooting"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_2171a6adef354733 -->"


def test_mrb12184_drive_root_lesson_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    pos = text.index(TIP)
    assert pos < eof
    window = text[pos : pos + 320]
    assert "find_upward_file" in window
    assert "parents[3]" in window
    assert "chair_log_freshness" in window


def test_mrb12184_bored_mute_lesson_not_duplicated_in_harvest():
    harvest = HARVEST.read_text(encoding="utf-8")
    trouble = TROUBLESHOOTING.read_text(encoding="utf-8")
    assert "Non-chair monitor: ear-relay" not in harvest
    assert "Non-chair monitor: `!bored` with no Jeeves reply" in trouble
    assert "Do not park under `harvest/SKILL.md`" in trouble